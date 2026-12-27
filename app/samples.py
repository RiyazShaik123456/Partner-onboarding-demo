"""Fictional sample documents, dated relative to today so the demo never goes stale."""
from datetime import timedelta

from . import config, rules

PERSON = {"first_name": "Asha", "middle_name": "Rani", "last_name": "Demo", "dob": "1995-04-12",
          "country": "India", "address": "12 Example Street, Indiranagar, Bengaluru 560038"}

SCENARIOS = {
    "valid": "Everything correct: should be onboarded",
    "expired-id": "ID expired yesterday: rejected",
    "old-poa": "Proof of address older than 6 months: rejected",
    "name-mismatch": "Different last name on proof of address: rejected",
    "forged": "Mock tool flags forgery: rejected automatically",
    "passport": "Passport as ID and a health insurance as address proof: onboarded",
    "mobile-bill": "Mobile phone bill as address proof: rejected",
    "aadhaar": "Aadhaar card (no expiry date) as ID: onboarded",
}


def make_pdf(lines: list) -> bytes:
    """A minimal one-page text PDF."""
    escape = lambda s: s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = "BT /F1 12 Tf 50 780 Td 20 TL " + " ".join(f"({escape(line)}) Tj T*" for line in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream.encode('latin-1'))} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def document(scenario: str, kind: str) -> bytes:
    today = config.today()
    head = ["FICTIONAL SAMPLE - NOT A REAL DOCUMENT"]
    mark = "Authenticity: FORGED" if scenario == "forged" and kind == "id" else "Authenticity: GENUINE"
    if kind == "id":
        expiry = today - timedelta(days=1) if scenario == "expired-id" else today + timedelta(days=900)
        lines = ["Document type: National Identity Card", "Issuing country: India",
                 f"First name: {PERSON['first_name']}", f"Middle name: {PERSON['middle_name']}",
                 f"Last name: {PERSON['last_name']}", f"DOB: {PERSON['dob']}", "ID number: SAMPLE-0000-1111",
                 f"Expiry date: {expiry}", "Has photo: Yes"]
        if scenario == "passport":
            lines[0] = "Document type: Passport"
        if scenario == "aadhaar":
            lines[0] = "Document type: Aadhaar card"
            lines.remove(f"Expiry date: {expiry}")
    else:
        issued = today - timedelta(days=30)
        if scenario == "old-poa":
            issued = rules.months_before(today, 6) - timedelta(days=1)
        last = "Sample" if scenario == "name-mismatch" else PERSON["last_name"]
        lines = ["Document type: Electricity bill", "Issuer: Example State Electricity Board",
                 "Issuer type: Government", f"First name: {PERSON['first_name']}",
                 f"Middle name: {PERSON['middle_name']}", f"Last name: {last}",
                 f"Address: {PERSON['address']}", "Country: India", f"Issue date: {issued}"]
        if scenario == "passport":
            lines[:3] = ["Document type: Health insurance", "Issuer: Example Insurance Company", "Issuer type: Regulated"]
        if scenario == "mobile-bill":
            lines[:3] = ["Document type: Mobile phone bill", "Issuer: Example Telecom", "Issuer type: Regulated"]
    return make_pdf(head + lines + [mark])
