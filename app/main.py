import hashlib
import hmac
import logging
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel, Field

from . import chat, config, extract, llm, notify, pages, pipeline, samples, storage

app = FastAPI(title="Partner onboarding", docs_url=None, redoc_url=None, openapi_url=None)
SESSION = "admin_session"
SESSION_SECONDS = 8 * 3600


def signature(expires: str) -> str:
    """Signed with the admin password, so no server-side session storage is needed."""
    return hmac.new(config.env("ADMIN_KEY").encode(), expires.encode(), hashlib.sha256).hexdigest()


def admin_key_set():
    if not config.env("ADMIN_KEY"):
        raise HTTPException(503, "Set the ADMIN_KEY environment variable to use the dashboard.")


def logged_in(request: Request) -> bool:
    admin_key_set()
    expires, _, signed = request.cookies.get(SESSION, "").partition(".")
    return (expires.isdigit() and int(expires) > time.time()
            and secrets.compare_digest(signed.encode(), signature(expires).encode()))


def admin_only(request: Request):
    if not logged_in(request):
        raise HTTPException(303, headers={"Location": "/admin/login"})


def same_origin(request: Request):
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "Cross-site request refused")


def base_url(request: Request) -> str:
    if config.env("PUBLIC_BASE_URL"):
        return config.env("PUBLIC_BASE_URL").rstrip("/")
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0]
    return f"{scheme}://{request.headers.get('host')}"


def find_invite(token: str):
    record = storage.get(f"invite:{token}") if len(token) <= 64 else None
    if not record:
        return None, HTMLResponse(pages.message("Link not found", "This link is not valid. Please ask for a new one."), 404)
    if record["status"] != "onboarded" and datetime.now(timezone.utc) > datetime.fromisoformat(record["expires"]):
        return None, HTMLResponse(pages.message("Link expired", "Please ask the team for a new link."), 410)
    return record, None


@app.get("/", response_class=HTMLResponse)
def home():
    return pages.home()


@app.get("/admin/login", response_class=HTMLResponse, dependencies=[Depends(admin_key_set)])
def login_page():
    return pages.login()


@app.post("/admin/login", dependencies=[Depends(admin_key_set), Depends(same_origin)])
def log_in(request: Request, username: str = Form(..., max_length=60), password: str = Form(..., max_length=200)):
    user_ok = secrets.compare_digest(username.strip().encode(), config.env("ADMIN_USER", "admin").encode())
    password_ok = secrets.compare_digest(password.encode(), config.env("ADMIN_KEY").encode())
    if not (user_ok and password_ok):
        time.sleep(1)  # slows down password guessing
        return HTMLResponse(pages.login("Wrong username or password. Please try again."), 401)
    expires = str(int(time.time()) + SESSION_SECONDS)
    response = RedirectResponse("/admin", status_code=303)
    response.set_cookie(SESSION, f"{expires}.{signature(expires)}", max_age=SESSION_SECONDS, httponly=True,
                        samesite="strict", secure=base_url(request).startswith("https"))
    return response


@app.post("/admin/logout", dependencies=[Depends(same_origin)])
def log_out():
    response = RedirectResponse("/admin/login", status_code=303)
    response.delete_cookie(SESSION)
    return response


@app.get("/health")
def health():
    return {"status": "ok", "storage": "redis" if storage.persistent() else "memory",
            "ai": llm.provider() or "off"}


@app.get("/admin", response_class=HTMLResponse, dependencies=[Depends(admin_only)])
def dashboard():
    invites = [storage.get(f"invite:{token}") for token in storage.items("invites")]
    return pages.admin([i for i in invites if i], storage.items("notifications"), storage.items("outbox"),
                       storage.persistent(), config.ai_enabled())


def clean_email(email: str) -> str:
    email = email.strip()
    if "@" not in email or any(c.isspace() for c in email) or "," in email:
        raise HTTPException(422, "Enter one valid email address")
    return email


def new_record(request: Request, name: str, email: str, phone: str, source: str) -> dict:
    token = secrets.token_urlsafe(32)
    return {"token": token, "name": " ".join(name.split())[:100], "email": email, "status": "invited",
            "source": source, "phone": "".join(c for c in phone if c in "0123456789"), "report": [],
            "attempts": 0, "reasons": [], "internal": [],
            "expires": (datetime.now(timezone.utc) + timedelta(days=config.INVITE_DAYS)).isoformat(),
            "link": f"{base_url(request)}/apply/{token}"}


def save_new(record: dict) -> None:
    storage.put(f"invite:{record['token']}", record)
    storage.add("invites", record["token"])


@app.post("/admin/invite", dependencies=[Depends(admin_only), Depends(same_origin)])
def create_invite(request: Request, name: str = Form(..., max_length=100), email: str = Form(..., max_length=120),
                  phone: str = Form("", max_length=20)):
    record = new_record(request, name, clean_email(email), phone, "invite")
    save_new(record)
    notify.invite(record)
    return RedirectResponse("/admin", status_code=303)


@app.post("/admin/test-message", dependencies=[Depends(admin_only), Depends(same_origin)])
def test_message(email: str = Form("", max_length=120), phone: str = Form("", max_length=20)):
    body = "Test message from your partner onboarding website."
    if email.strip():
        notify.send_email(clean_email(email), "Test message", body)
    notify.send_whatsapp(phone, body)
    return RedirectResponse("/admin#messages", status_code=303)


@app.post("/admin/test-ai", dependencies=[Depends(admin_only), Depends(same_origin)])
def test_ai():
    """Reads a fictional sample with the AI model and reports the result under Notifications."""
    if not llm.provider():
        notify.team("AI test: no AI key is set.")
    else:
        try:
            found = extract.read(samples.document("valid", "id"), "id")
            notify.team(f"AI test passed ({llm.provider()}). Read first name: {found.get('first_name') or 'nothing'}.")
        except Exception as problem:
            logging.exception("AI test failed")
            notify.team(f"AI test failed. {llm.explain(problem)}")
    return RedirectResponse("/admin#notifications", status_code=303)


def application(first_name: str = Form(..., max_length=60), middle_name: str = Form("", max_length=60),
                last_name: str = Form(..., max_length=60), dob: str = Form(..., max_length=10),
                spouse_name: str = Form("", max_length=60), country: str = Form(..., max_length=60),
                address: str = Form(..., max_length=300), consent: str = Form(""),
                id_file: UploadFile = File(...), poa_file: UploadFile = File(...)):
    """The fields shared by the public page and the invite link."""
    form = {"first_name": first_name, "middle_name": middle_name, "last_name": last_name,
            "spouse_name": spouse_name, "dob": dob, "country": country, "address": address}
    return {"form": form, "consent": consent, "uploads": (id_file, poa_file)}


def read_files(sent: dict):
    if sent["consent"] != "yes":
        return None, HTMLResponse(pages.message("Consent needed", "Go back and tick the consent box."), 400)
    files = []
    for upload in sent["uploads"]:
        data = upload.file.read(config.MAX_FILE_BYTES + 1)
        if len(data) > config.MAX_FILE_BYTES or not extract.media_type(data):
            return None, HTMLResponse(pages.message("File not accepted", "Upload a PDF, JPG or PNG up to 2 MB. Go back and try again."), 400)
        files.append(data)
    return files, None


def verify(record: dict, form: dict, files: list, is_new: bool = False):
    try:
        result = pipeline.run(form, files[0], files[1], config.today())
    except Exception as problem:  # e.g. the AI service is down: do not reject the partner for that
        logging.exception("Verification could not run")
        notify.team(f"Check could not run for {record['name']}. {llm.explain(problem)}")
        return HTMLResponse(pages.message("Please try again later", "We could not check your documents just now. Nothing was decided."), 503)

    flags = result["forgery"]
    internal = [f"{name}: authentication tool says {value.upper().replace('_', ' ')} (mock)"
                for name, value in flags.items() if value != "clear"]
    record.update(status=result["decision"], reasons=result["reasons"], report=result["report"],
                  attempts=record["attempts"] + 1,
                  submitted_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                  internal=internal + (result["reasons"] if result["decision"] == "rejected" else []))
    official = result.get("official_name")
    if official:
        record["official"] = official
        record["name"] = " ".join(part for part in official.values() if part)
    if is_new:
        save_new(record)
    else:
        storage.put(f"invite:{record['token']}", record)  # uploaded files are never saved

    if record["status"] == "onboarded":
        notify.onboarded(record)
        notify.team(f"{record['name']} ({record['email']}) is onboarded.")
    else:
        notify.rejected(record)
        notify.team(f"{record['name']} ({record['email']}) was rejected: {'; '.join(record['internal'])}")
    return RedirectResponse(f"/apply/{record['token']}", status_code=303)


@app.post("/apply", dependencies=[Depends(same_origin)])
def apply_on_website(request: Request, email: str = Form(..., max_length=120), phone: str = Form("", max_length=20),
                     sent: dict = Depends(application)):
    email = clean_email(email)
    files, error = read_files(sent)
    if error:
        return error
    day = f"website:{config.today()}"
    used = storage.get(day) or 0
    if used >= int(config.env("MAX_WEBSITE_PER_DAY", "50")):
        return HTMLResponse(pages.message("Please try tomorrow", "We have reached today's limit for applications."), 429)
    storage.put(day, used + 1)
    name = f"{sent['form']['first_name']} {sent['form']['last_name']}"
    return verify(new_record(request, name, email, phone, "self"), sent["form"], files, is_new=True)


@app.get("/apply/{token}", response_class=HTMLResponse)
def show_form(token: str):
    record, error = find_invite(token)
    return error or pages.partner(record)


@app.post("/apply/{token}", dependencies=[Depends(same_origin)])
def submit(token: str, sent: dict = Depends(application)):
    record, error = find_invite(token)
    if error:
        return error
    if record["status"] == "onboarded":
        return RedirectResponse(f"/apply/{token}", status_code=303)
    files, error = read_files(sent)
    return error or verify(record, sent["form"], files)


class Question(BaseModel):
    question: str = Field(..., min_length=1, max_length=300)


@app.post("/apply/{token}/chat", dependencies=[Depends(same_origin)])
def ask(token: str, body: Question):
    record, error = find_invite(token)
    if error:
        raise HTTPException(error.status_code, "Link not available")
    asked = record.get("questions", 0)
    if asked >= chat.MAX_QUESTIONS:
        return {"answer": "You have reached the question limit. Please contact the team."}
    record["questions"] = asked + 1
    storage.put(f"invite:{token}", record)
    return {"answer": chat.answer(body.question, record)}


@app.get("/samples", response_class=HTMLResponse)
def sample_list():
    return pages.sample_page()


@app.get("/samples/{scenario}/{kind}.pdf")
def sample_file(scenario: str, kind: str):
    if scenario not in samples.SCENARIOS or kind not in ("id", "poa"):
        raise HTTPException(404)
    return Response(samples.document(scenario, kind), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{scenario}-{kind}.pdf"'})
