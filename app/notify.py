"""Partner emails and team notifications. Both are always recorded on the dashboard;
email is also sent when SMTP is configured."""
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage

from . import config, storage


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def send(to: str, subject: str, body: str) -> str:
    if not config.env("SMTP_HOST"):
        status = "not sent (email not configured)"
    else:
        try:
            message = EmailMessage()
            message["From"] = config.env("SMTP_FROM") or config.env("SMTP_USER")
            message["To"] = to
            message["Subject"] = subject
            message.set_content(body)
            with smtplib.SMTP(config.env("SMTP_HOST"), int(config.env("SMTP_PORT", "587")), timeout=10) as server:
                server.starttls()
                server.login(config.env("SMTP_USER"), config.env("SMTP_PASSWORD"))
                server.send_message(message)
            status = "sent"
        except Exception as error:  # an email problem must not undo the decision
            status = f"failed ({type(error).__name__})"
    storage.add("outbox", {"at": _now(), "to": to, "subject": subject, "body": body, "status": status})
    return status


def team(text: str) -> None:
    storage.add("notifications", {"at": _now(), "text": text})
    if config.env("ADMIN_EMAIL"):
        send(config.env("ADMIN_EMAIL"), "Partner onboarding update", text)


def invite(record: dict) -> None:
    send(record["email"], "Your partner onboarding link",
         f"Hello {record['name']},\n\nPlease complete your details and upload your ID card and proof of address:\n"
         f"{record['link']}\n\nThe link works for {config.INVITE_DAYS} days.")


def rejected(record: dict) -> None:
    reasons = "\n".join(f"- {reason}" for reason in record["reasons"])
    send(record["email"], "Your onboarding application needs changes",
         f"Hello {record['name']},\n\nWe could not onboard you yet:\n{reasons}\n\n"
         f"Please correct this and submit again using the same link:\n{record['link']}")


def onboarded(record: dict) -> None:
    send(record["email"], "You are onboarded",
         f"Hello {record['name']},\n\nYour documents were accepted and you are now onboarded as our partner.")
