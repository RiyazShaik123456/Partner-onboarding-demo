"""Partner and team messages by email and WhatsApp. Every attempt is recorded on the dashboard with its status."""
import base64
import json
import logging
import smtplib
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage

from . import config, storage


def _record(channel: str, to: str, subject: str, body: str, status: str) -> str:
    storage.add("outbox", {"at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "channel": channel,
                           "to": to, "subject": subject, "body": body, "status": status})
    return status


def send_email(to: str, subject: str, body: str) -> str:
    if not (config.env("SMTP_HOST") and config.env("SMTP_USER") and config.env("SMTP_PASSWORD")):
        return _record("Email", to, subject, body, "not sent: SMTP_HOST, SMTP_USER or SMTP_PASSWORD is missing")
    message = EmailMessage()
    message["From"] = config.env("SMTP_FROM") or config.env("SMTP_USER")
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    return _record("Email", to, subject, body, _deliver(message))


def _deliver(message: EmailMessage) -> str:
    """Try the configured port, then the other standard one if the connection fails before sending."""
    host = config.env("SMTP_HOST")
    port = int(config.env("SMTP_PORT") or "587")
    password = config.env("SMTP_PASSWORD")
    if "gmail" in host.lower():
        password = password.replace(" ", "")  # Google shows app passwords in groups of four
    problems = []
    for number in dict.fromkeys([port, 465 if port != 465 else 587]):
        sending = False
        try:
            connect = smtplib.SMTP_SSL if number == 465 else smtplib.SMTP
            with connect(host, number, timeout=10) as server:
                if number != 465:
                    server.starttls()
                server.login(config.env("SMTP_USER"), password)
                sending = True
                server.send_message(message)
            return "sent"
        except smtplib.SMTPAuthenticationError:
            return "failed: the mail server refused the username or password (for Gmail use an app password)"
        except Exception as error:  # a message problem must not undo the decision
            logging.exception("Email failed on port %s", number)
            problems.append(f"port {number}: {type(error).__name__}")
            if sending:  # it may already have gone; do not send twice
                break
    return "failed: " + "; ".join(problems)


def whatsapp_number(phone: str) -> str:
    digits = "".join(c for c in str(phone or "") if c in "0123456789")
    if len(digits) == 10:  # a number typed without the country code
        digits = config.env("DEFAULT_COUNTRY_CODE", "91") + digits
    return digits


def send_whatsapp(phone: str, body: str) -> str:
    """Automatic WhatsApp through Twilio. The receiver must have joined the Twilio Sandbox."""
    to = whatsapp_number(phone)
    if not to:
        return ""
    sid, token = config.env("TWILIO_ACCOUNT_SID"), config.env("TWILIO_AUTH_TOKEN")
    if not (sid and token):
        return _record("WhatsApp", to, "WhatsApp message", body,
                       "not sent: TWILIO_ACCOUNT_SID or TWILIO_AUTH_TOKEN is missing")
    sender = config.env("TWILIO_WHATSAPP_FROM", "+14155238886").removeprefix("whatsapp:")
    data = urllib.parse.urlencode({"From": f"whatsapp:{sender}", "To": f"whatsapp:+{to}", "Body": body[:1500]})
    url = config.env("TWILIO_API_BASE", "https://api.twilio.com") + f"/2010-04-01/Accounts/{urllib.parse.quote(sid)}/Messages.json"
    request = urllib.request.Request(url, data=data.encode(), method="POST", headers={
        "Authorization": "Basic " + base64.b64encode(f"{sid}:{token}".encode()).decode(),
        "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            status = f"accepted by Twilio ({json.load(response).get('status', 'queued')}); check the phone"
    except urllib.error.HTTPError as error:
        try:
            detail = json.load(error).get("message", "")
        except Exception:
            detail = ""
        status = f"failed: Twilio error {error.code}. {detail}"[:300]
    except Exception as error:
        logging.exception("WhatsApp failed")
        status = f"failed: {type(error).__name__}"
    return _record("WhatsApp", to, "WhatsApp message", body, status)


def partner(record: dict, subject: str, body: str) -> None:
    send_email(record["email"], subject, body)
    send_whatsapp(record.get("phone", ""), body)


def greeting(record: dict) -> str:
    """Names are typed by the public, so links and symbols are removed before they go into a message."""
    name = "".join(c if c.isalpha() or c in " '-" or c.isspace() else " " for c in record["name"])
    return "Hello " + (" ".join(name.split())[:60] or "partner")


def team(text: str) -> None:
    storage.add("notifications", {"at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "text": text})
    if config.env("ADMIN_EMAIL"):
        send_email(config.env("ADMIN_EMAIL"), "Partner onboarding update", text)
    if config.env("ADMIN_WHATSAPP"):
        send_whatsapp(config.env("ADMIN_WHATSAPP"), text)


def invite(record: dict) -> None:
    partner(record, "Your partner onboarding link",
            f"{greeting(record)},\n\nPlease complete your details and upload your ID and proof of address:\n"
            f"{record['link']}\n\nThe link works for {config.INVITE_DAYS} days.")


def rejected(record: dict) -> None:
    reasons = "\n".join(f"- {reason}" for reason in record["reasons"])
    partner(record, "Your onboarding application needs changes",
            f"{greeting(record)},\n\nWe could not onboard you yet:\n{reasons}\n\n"
            f"Please correct this and submit again using the same link:\n{record['link']}")


def onboarded(record: dict) -> None:
    partner(record, "You are onboarded",
            f"{greeting(record)},\n\nYour documents were accepted and you are now onboarded as our partner.")
