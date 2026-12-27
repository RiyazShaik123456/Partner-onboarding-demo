import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

from . import chat, config, extract, notify, pages, pipeline, samples, storage

app = FastAPI(title="Partner onboarding", docs_url=None, redoc_url=None, openapi_url=None)
basic = HTTPBasic()


def admin_only(credentials: HTTPBasicCredentials = Depends(basic)):
    key = config.env("ADMIN_KEY")
    if not key:
        raise HTTPException(503, "Set the ADMIN_KEY environment variable to use the dashboard.")
    if not secrets.compare_digest(credentials.password.encode(), key.encode()):
        raise HTTPException(401, "Wrong password", headers={"WWW-Authenticate": "Basic"})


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


@app.get("/health")
def health():
    return {"status": "ok", "storage": "redis" if storage.persistent() else "memory",
            "ai": config.ai_enabled()}


@app.get("/admin", response_class=HTMLResponse, dependencies=[Depends(admin_only)])
def dashboard():
    invites = [storage.get(f"invite:{token}") for token in storage.items("invites")]
    return pages.admin([i for i in invites if i], storage.items("notifications"), storage.items("outbox"),
                       storage.persistent(), config.ai_enabled())


@app.post("/admin/invite", dependencies=[Depends(admin_only), Depends(same_origin)])
def create_invite(request: Request, name: str = Form(..., max_length=100), email: str = Form(..., max_length=120),
                  phone: str = Form("", max_length=20)):
    email = email.strip()
    if "@" not in email or any(c.isspace() for c in email) or "," in email:
        raise HTTPException(422, "Enter one valid email address")
    token = secrets.token_urlsafe(32)
    record = {"token": token, "name": " ".join(name.split()), "email": email, "status": "invited",
              "phone": "".join(c for c in phone if c in "0123456789"), "report": [],
              "attempts": 0, "reasons": [], "internal": [],
              "expires": (datetime.now(timezone.utc) + timedelta(days=config.INVITE_DAYS)).isoformat(),
              "link": f"{base_url(request)}/apply/{token}"}
    storage.put(f"invite:{token}", record)
    storage.add("invites", token)
    notify.invite(record)
    return RedirectResponse("/admin", status_code=303)


@app.get("/apply/{token}", response_class=HTMLResponse)
def show_form(token: str):
    record, error = find_invite(token)
    return error or pages.partner(record)


@app.post("/apply/{token}", dependencies=[Depends(same_origin)])
def submit(token: str,
           first_name: str = Form(..., max_length=60), middle_name: str = Form("", max_length=60),
           last_name: str = Form(..., max_length=60), dob: str = Form(..., max_length=10),
           spouse_name: str = Form("", max_length=60),
           country: str = Form(..., max_length=60), address: str = Form(..., max_length=300),
           consent: str = Form(""), id_file: UploadFile = File(...), poa_file: UploadFile = File(...)):
    record, error = find_invite(token)
    if error:
        return error
    if record["status"] == "onboarded":
        return RedirectResponse(f"/apply/{token}", status_code=303)
    if consent != "yes":
        return HTMLResponse(pages.message("Consent needed", "Go back and tick the consent box."), 400)
    files = []
    for upload in (id_file, poa_file):
        data = upload.file.read(config.MAX_FILE_BYTES + 1)
        if len(data) > config.MAX_FILE_BYTES or not extract.media_type(data):
            return HTMLResponse(pages.message("File not accepted", "Upload a PDF, JPG or PNG up to 2 MB. Go back and try again."), 400)
        files.append(data)

    form = {"first_name": first_name, "middle_name": middle_name, "last_name": last_name, "spouse_name": spouse_name,
            "dob": dob, "country": country, "address": address}
    try:
        result = pipeline.run(form, files[0], files[1], config.today())
    except Exception as problem:  # e.g. the AI service is down: do not reject the partner for that
        notify.team(f"Check could not run for {record['name']} ({type(problem).__name__}).")
        return HTMLResponse(pages.message("Please try again later", "We could not check your documents just now. Nothing was decided."), 503)

    flags = result["forgery"]
    internal = [f"{name}: authentication tool says {value.upper().replace('_', ' ')} (mock)"
                for name, value in flags.items() if value != "clear"]
    record.update(status=result["decision"], reasons=result["reasons"], report=result["report"], attempts=record["attempts"] + 1,
                  internal=internal + (result["reasons"] if result["decision"] == "rejected" else []))
    official = result.get("official_name")
    if official:
        record["official"] = official
        record["name"] = " ".join(part for part in official.values() if part)
    storage.put(f"invite:{token}", record)  # uploaded files are never saved

    if record["status"] == "onboarded":
        notify.onboarded(record)
        notify.team(f"{record['name']} ({record['email']}) is onboarded.")
    else:
        notify.rejected(record)
        notify.team(f"{record['name']} ({record['email']}) was rejected: {'; '.join(record['internal'])}")
    return RedirectResponse(f"/apply/{token}", status_code=303)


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
