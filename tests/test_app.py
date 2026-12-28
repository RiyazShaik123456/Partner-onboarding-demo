import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import chat, config, extract, pipeline, rules, samples, storage
from app.main import app



def login(client, password="test-key"):
    return client.post("/admin/login", data={"username": "admin", "password": password})


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in ("KV_REST_API_URL", "UPSTASH_REDIS_REST_URL", "AZURE_OPENAI_API_KEY", "GEMINI_API_KEY",
                 "GOOGLE_API_KEY", "GEMINI_BASE_URL", "GEMINI_MODEL", "SMTP_HOST",
                 "ADMIN_EMAIL", "PUBLIC_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ADMIN_KEY", "test-key")
    storage.clear_memory()


def invite(client):
    login(client)
    client.post("/admin/invite", data={"name": "Asha", "email": "asha@example.com"})
    token = storage.items("invites")[0]
    return f"/apply/{token}"


def submit(client, path, scenario, **changes):
    files = {"id_file": ("id.pdf", samples.document(scenario, "id"), "application/pdf"),
             "poa_file": ("poa.pdf", samples.document(scenario, "poa"), "application/pdf")}
    return client.post(path, data={**samples.PERSON, "consent": "yes", **changes}, files=files)


def test_valid_partner_is_onboarded():
    client = TestClient(app)
    path = invite(client)
    page = submit(client, path, "valid")
    assert "<h1>Onboarded</h1>" in page.text
    assert "is onboarded" in storage.items("notifications")[0]["text"]


@pytest.mark.parametrize("scenario,expected", [
    ("expired-id", "it expired on"), ("old-poa", "older than 6 months"),
    ("name-mismatch", "last name does not match"), ("mobile-bill", "mobile phone bills are not accepted")])
def test_rejections(scenario, expected):
    client = TestClient(app)
    path = invite(client)
    page = submit(client, path, scenario)
    assert "Not approved yet" in page.text and expected in page.text
    assert "rejected" in storage.items("notifications")[0]["text"]
    assert path in storage.items("outbox")[0]["body"]  # same link again


def test_forgery_is_generic_for_partner_and_detailed_for_team():
    client = TestClient(app)
    path = invite(client)
    page = submit(client, path, "forged")
    assert "verify your document" in page.text
    assert "FORGED" not in page.text and "FORGED" not in storage.items("outbox")[0]["body"]
    assert "FORGED" in storage.items("notifications")[0]["text"]


def test_resubmit_after_rejection():
    client = TestClient(app)
    path = invite(client)
    submit(client, path, "old-poa")
    assert "<h1>Onboarded</h1>" in submit(client, path, "valid").text
    assert storage.get(f"invite:{path.split('/')[-1]}")["attempts"] == 2


def test_form_mismatch():
    client = TestClient(app)
    path = invite(client)
    page = submit(client, path, "valid", dob="1990-01-01")
    assert "Date of birth on the form does not match" in page.text


def test_dashboard_needs_login(monkeypatch):
    client = TestClient(app)
    response = client.get("/admin", follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/admin/login"
    assert login(client, "wrong").status_code == 401
    client.cookies.set("admin_session", "9999999999.forged")
    assert "Admin login" in client.get("/admin").text
    client.cookies.clear()
    assert "Total partners" in login(client).text
    client.post("/admin/logout")
    assert "Total partners" not in client.get("/admin").text
    monkeypatch.delenv("ADMIN_KEY")
    assert client.get("/admin").status_code == 503


def test_cross_site_post_is_refused():
    client = TestClient(app)
    login(client)
    response = client.post("/admin/invite", headers={"origin": "https://other.example"},
                           data={"name": "A", "email": "a@example.com"})
    assert response.status_code == 403


def test_bad_link_and_bad_file():
    client = TestClient(app)
    assert client.get("/apply/nope").status_code == 404
    path = invite(client)
    files = {"id_file": ("a.txt", b"hello", "text/plain"), "poa_file": ("b.txt", b"hello", "text/plain")}
    assert client.post(path, data={**samples.PERSON, "consent": "yes"}, files=files).status_code == 400


def test_user_text_is_escaped():
    client = TestClient(app)
    login(client)
    client.post("/admin/invite", data={"name": "<script>x</script>", "email": "a@example.com"})
    assert "<script>" not in client.get("/admin").text


def good_documents():
    today = date(2026, 12, 27)
    identity = extract.parse_lines(extract.pdf_text(samples.document("valid", "id")), extract.ID_FIELDS)
    poa = extract.parse_lines(extract.pdf_text(samples.document("valid", "poa")), extract.POA_FIELDS)
    identity["expiry_date"], poa["issue_date"] = "2027-01-01", "2026-12-01"
    return identity, poa, today


def test_date_boundaries():
    identity, poa, today = good_documents()
    form = dict(samples.PERSON)
    identity["expiry_date"], poa["issue_date"] = "2026-12-27", "2026-06-27"
    assert rules.evaluate(form, identity, poa, today) == []
    identity["expiry_date"], poa["issue_date"] = "2026-12-26", "2026-06-26"
    assert len(rules.evaluate(form, identity, poa, today)) == 2
    identity["expiry_date"], poa["issue_date"] = "2027-01-01", "2026-12-28"
    assert rules.evaluate(form, identity, poa, today) == ["Proof of address: issue date is in the future."]
    assert rules.months_before(date(2026, 8, 31), 6) == date(2026, 2, 28)


@pytest.mark.parametrize("target,field,value", [
    ("identity", "has_photo", False), ("identity", "id_number", ""), ("identity", "expiry_date", ""),
    ("identity", "document_type", "library card"), ("identity", "issuing_country", "Nepal"),
    ("poa", "issuer_type", "private"), ("poa", "address", ""),
    ("poa", "document_type", "shop receipt"), ("poa", "country", "Nepal")])
def test_each_rule_rejects(target, field, value):
    identity, poa, today = good_documents()
    {"identity": identity, "poa": poa}[target][field] = value
    assert rules.evaluate(dict(samples.PERSON), identity, poa, today)


def test_ai_reader_is_used_when_configured(monkeypatch):
    monkeypatch.setattr(config, "ai_enabled", lambda: True)
    identity, poa, _ = good_documents()
    monkeypatch.setattr(extract, "ai_read",
                        lambda data, text, schema: identity if schema is extract.IdentityFields else poa)
    png = b"\x89PNG\r\n\x1a\nfake"
    result = pipeline.run(dict(samples.PERSON), png, png, date(2026, 12, 27))
    assert result["decision"] == "onboarded"
    assert set(result["forgery"].values()) == {"not_checked"}


def test_passport_sample_is_onboarded():
    client = TestClient(app)
    assert "<h1>Onboarded</h1>" in submit(client, invite(client), "passport").text


def test_passport_from_another_country_is_accepted_but_expired_one_is_not():
    identity, poa, today = good_documents()
    identity.update(document_type="Passport", issuing_country="Nepal")
    assert rules.evaluate(dict(samples.PERSON), identity, poa, today) == []
    identity["expiry_date"] = "2026-12-26"
    assert rules.evaluate(dict(samples.PERSON), identity, poa, today)


@pytest.mark.parametrize("kind", [
    "Electricity bill", "Water bill", "Gas bill", "Municipality bill", "Road clearance bill", "Internet bill",
    "Wi-Fi bill", "Landline bill", "Radio bill", "Car insurance", "Home insurance", "Health insurance policy",
    "Property insurance", "Liability insurance"])
def test_accepted_proof_of_address(kind):
    identity, poa, today = good_documents()
    poa["document_type"] = kind
    assert rules.evaluate(dict(samples.PERSON), identity, poa, today) == []


@pytest.mark.parametrize("form_middle,id_middle", [("", ""), ("", "Rani"), ("Rani", ""), ("Devi", "Rani")])
def test_middle_name_never_rejects_and_id_wins(form_middle, id_middle):
    identity, poa, today = good_documents()
    identity["middle_name"] = id_middle
    form = dict(samples.PERSON, middle_name=form_middle)
    assert rules.evaluate(form, identity, poa, today) == []
    assert rules.official_name(form, identity)["middle_name"] == id_middle


@pytest.mark.parametrize("id_last,poa_last", [("Demo", "Demo"), ("Demo Kumar", "Demo"), ("Demo", "Demo Kumar")])
def test_spouse_name_after_surname(id_last, poa_last):
    identity, poa, today = good_documents()
    identity["last_name"], poa["last_name"] = id_last, poa_last
    form = dict(samples.PERSON, spouse_name="Kumar")
    assert rules.evaluate(form, identity, poa, today) == []
    assert rules.official_name(form, identity)["last_name"] == "Demo Kumar"


def test_extra_surname_without_spouse_name_is_rejected():
    identity, poa, today = good_documents()
    poa["last_name"] = "Demo Kumar"
    assert rules.evaluate(dict(samples.PERSON), identity, poa, today)


def test_given_names_printed_together_on_the_id():
    identity, poa, today = good_documents()
    identity.update(first_name="Asha Rani", middle_name="")
    for middle in ("", "Rani"):
        assert rules.evaluate(dict(samples.PERSON, middle_name=middle), identity, poa, today) == []


def test_wrong_surname_with_spouse_name_is_still_rejected():
    identity, poa, today = good_documents()
    identity["last_name"] = "Kumar"
    assert rules.evaluate(dict(samples.PERSON, spouse_name="Kumar"), identity, poa, today)


def test_record_takes_the_name_from_the_id():
    client = TestClient(app)
    path = invite(client)
    page = submit(client, path, "valid", middle_name="", spouse_name="Kumar")
    assert "Asha Rani Demo Kumar" in page.text


def ask(client, path, question):
    return client.post(path + "/chat", json={"question": question}).json()["answer"]


def test_report_shows_every_point_and_masks_the_id_number():
    client = TestClient(app)
    path = invite(client)
    page = submit(client, path, "valid").text
    for label in ("Document type", "Issued country", "Date of birth", "Photo", "Validity", "Issued by", "Issue date"):
        assert label in page
    assert "XXXX 1111" in page and "SAMPLE-0000-1111" not in page
    record = storage.get(f"invite:{path.split('/')[-1]}")
    assert "SAMPLE-0000-1111" not in str(record)
    assert all(item["ok"] is not False for item in record["report"])


def test_aadhaar_without_expiry_is_onboarded():
    client = TestClient(app)
    page = submit(client, invite(client), "aadhaar").text
    assert "<h1>Onboarded</h1>" in page and "No expiry date on this document type" in page


def test_chat_explains_the_rejection():
    client = TestClient(app)
    path = invite(client)
    assert "not submitted" in ask(client, path, "why was I rejected?")
    submit(client, path, "expired-id")
    assert "expired on" in ask(client, path, "why was my ID rejected?")
    assert "Mobile bills are not accepted" in ask(client, path, "which address proof is accepted?")


def test_chat_never_reveals_forgery_detail():
    client = TestClient(app)
    path = invite(client)
    submit(client, path, "forged")
    reply = ask(client, path, "why was my ID rejected? was it forged?")
    assert "verify your document" in reply and "FORGED" not in reply and "mock" not in reply.lower()


def test_chat_has_a_question_limit(monkeypatch):
    monkeypatch.setattr(chat, "MAX_QUESTIONS", 1)
    client = TestClient(app)
    path = invite(client)
    ask(client, path, "which id?")
    assert "limit" in ask(client, path, "which id?")


def test_whatsapp_share_link():
    client = TestClient(app)
    login(client)
    client.post("/admin/invite", data={"name": "A", "email": "a@example.com", "phone": "+91 90000-00000"})
    assert "https://wa.me/919000000000?text=" in client.get("/admin").text


def test_apply_from_the_main_page_appears_in_admin():
    client = TestClient(app)
    assert 'action="/apply"' in client.get("/").text
    page = submit(client, "/apply", "valid", email="new@example.com")
    assert "<h1>Onboarded</h1>" in page.text
    login(client)
    admin_page = client.get("/admin").text
    assert "Applied on website" in admin_page and "National Identity Card" in admin_page
    assert "Electricity bill" in admin_page


def test_website_applications_have_a_daily_limit(monkeypatch):
    monkeypatch.setenv("MAX_WEBSITE_PER_DAY", "1")
    client = TestClient(app)
    submit(client, "/apply", "valid", email="a@example.com")
    assert submit(client, "/apply", "valid", email="b@example.com").status_code == 429
