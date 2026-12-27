"""Business rules. Plain Python on purpose: the decision must be repeatable and explainable.
AI only reads the documents; it never decides."""
import calendar
import re
import unicodedata
from datetime import date

ID_TYPES = {
    "national identity card": "national identity card", "identity card": "national identity card",
    "national id card": "national identity card", "citizen card": "citizen card",
    "residency card": "residency card", "residence card": "residency card",
    "resident identity card": "residency card", "driving licence": "driving licence",
    "driving license": "driving licence", "police card": "police card", "passport": "passport", "residence certificate": "residency card",
    "aadhaar card": "aadhaar card", "aadhar card": "aadhaar card", "aadhaar": "aadhaar card",
    "pan card": "pan card", "permanent account number card": "pan card",
}
# These Indian documents carry no expiry date.
NO_EXPIRY = {"aadhaar card", "pan card"}
# Accepted proof of address. Add new types here.
POA_TYPES = {
    # utility and government bills
    "electricity bill", "water bill", "gas bill", "piped gas bill", "municipality bill", "municipal bill",
    "road clearance bill", "utility bill", "internet bill", "wifi bill", "wi fi bill", "broadband bill",
    "landline bill", "radio bill",
    # insurance
    "car insurance", "home insurance", "health insurance", "property insurance", "liability insurance",
    # official statements
    "bank statement", "government letter", "tax document", "registered rental agreement",
}
MOBILE_BILLS = {"mobile bill", "mobile phone bill", "mobile postpaid bill", "postpaid bill", "cell phone bill"}
OFFICIAL_ISSUERS = {"government", "regulated"}
COUNTRY_ALIASES = {
    "uae": "united arab emirates", "u a e": "united arab emirates", "bharat": "india",
    "uk": "united kingdom", "usa": "united states", "united states of america": "united states",
}
ADDRESS_WORDS = {"rd": "road", "st": "street", "apt": "apartment", "bldg": "building", "flr": "floor"}


def norm(text) -> str:
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^\w\s]|_", " ", text).split())


def country(text) -> str:
    value = norm(text)
    return COUNTRY_ALIASES.get(value, value)


def address_tokens(text, current_country: str) -> set:
    cleaned = f" {norm(text)} "
    names = [current_country] + [k for k, v in COUNTRY_ALIASES.items() if v == current_country]
    for name in names:
        if name:
            cleaned = cleaned.replace(f" {name} ", " ")
    return {ADDRESS_WORDS.get(word, word) for word in cleaned.split()}


def parse_date(value):
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        return None


def months_before(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def first_name_matches(value, identity: dict, form: dict) -> bool:
    """Middle names are optional. Some IDs print first and middle name together."""
    on_id, given = norm(identity.get("first_name")), norm(value)
    if not given or not on_id:
        return False
    if norm(form.get("first_name")) == on_id:
        return given == on_id
    # ID has "Asha Rani" as given names; form or address proof says "Asha".
    return not norm(identity.get("middle_name")) and on_id.startswith(given + " ")


def last_names(form: dict) -> set:
    """The surname, with or without the spouse name after it."""
    surname, spouse = norm(form.get("last_name")), norm(form.get("spouse_name"))
    if not spouse:
        return {surname}
    surname = surname.removesuffix(" " + spouse)
    return {surname, f"{surname} {spouse}"}


def official_name(form: dict, identity: dict) -> dict:
    """The ID has priority: names are taken from it, then the spouse name is added after the surname."""
    name = {key: " ".join(str(identity.get(key) or "").split())
            for key in ("first_name", "middle_name", "last_name")}
    spouse = " ".join(str(form.get("spouse_name") or "").split())
    if spouse and not f" {norm(name['last_name'])}".endswith(f" {norm(spouse)}"):
        name["last_name"] = f"{name['last_name']} {spouse}"
    return name


def masked(number) -> str:
    """Never show or store a full ID number."""
    tail = re.sub(r"\W", "", str(number or ""))[-4:]
    return f"XXXX {tail}" if tail else ""


def full_name(data: dict) -> str:
    return " ".join(str(data.get(k) or "").strip() for k in ("first_name", "middle_name", "last_name")
                    if str(data.get(k) or "").strip())


def nice_date(value) -> str:
    parsed = parse_date(value)
    return f"{parsed:%d %b %Y}" if parsed else str(value or "")


def point(group: str, label: str, value, problems=(), info: bool = False) -> dict:
    """One line of the verification report."""
    problems = [p for p in problems if p]
    ok = False if problems else (None if info else True)
    return {"group": group, "label": label, "value": str(value or "Not found"), "ok": ok, "problems": problems}


def checks(form: dict, identity: dict, poa: dict, submitted: date) -> list:
    home = country(form.get("country"))
    kind = ID_TYPES.get(norm(identity.get("document_type")))
    points = []

    def missing(field, label):
        return "" if norm(identity.get(field)) else f"ID card: {label} is missing or unreadable."

    # ---- identity document ----
    group = "ID document"
    points.append(point(group, "Document type", identity.get("document_type"),
                        [] if kind else ["ID card: this document type is not accepted."]))
    issued_in = []
    if not norm(identity.get("issuing_country")):
        issued_in = ["ID card: issuing country is missing or unreadable."]
    elif kind != "passport" and country(identity.get("issuing_country")) != home:
        issued_in = ["ID card: it must be issued in your current country of residence."]
    points.append(point(group, "Issued country", identity.get("issuing_country"), issued_in))
    points.append(point(group, "Name on ID", full_name(identity),
                        [missing("first_name", "first name"), missing("last_name", "last name")]))
    points.append(point(group, "Date of birth", nice_date(identity.get("dob")), [missing("dob", "date of birth")]))
    has_photo = identity.get("has_photo") is True
    points.append(point(group, "Photo", "Present" if has_photo else "Not found",
                        [] if has_photo else ["ID card: no photo was found."]))
    points.append(point(group, "ID number", masked(identity.get("id_number")),
                        [missing("id_number", "government ID number")]))
    expiry = parse_date(identity.get("expiry_date"))
    validity, shown = [], f"Valid until {nice_date(identity.get('expiry_date'))}"
    if not norm(identity.get("expiry_date")):
        if kind in NO_EXPIRY:
            shown = "No expiry date on this document type"
        else:
            validity, shown = ["ID card: expiry date is missing or unreadable."], "Not found"
    elif not expiry:
        validity = ["ID card: expiry date is unreadable."]
    elif expiry < submitted:
        validity, shown = [f"ID card: it expired on {expiry:%d %b %Y}."], f"Expired on {expiry:%d %b %Y}"
    points.append(point(group, "Validity", shown, validity))

    # ---- proof of address ----
    group = "Proof of address"
    poa_type = norm(poa.get("document_type")).removesuffix(" policy")
    type_problem = []
    if poa_type in MOBILE_BILLS:
        type_problem = ["Proof of address: mobile phone bills are not accepted."]
    elif poa_type not in POA_TYPES:
        type_problem = ["Proof of address: this document type is not accepted."]
    points.append(point(group, "Document type", poa.get("document_type"), type_problem))
    official = norm(poa.get("issuer_type")) in OFFICIAL_ISSUERS and norm(poa.get("issuer"))
    points.append(point(group, "Issued by", poa.get("issuer"),
                        [] if official else ["Proof of address: it must come from a government or regulated source."]))
    names = []
    if not norm(poa.get("first_name")):
        names.append("Proof of address: first name is missing.")
    elif not first_name_matches(poa.get("first_name"), identity, form):
        names.append("Proof of address: first name does not match the ID card.")
    if not norm(poa.get("last_name")):
        names.append("Proof of address: last name is missing.")
    elif norm(poa.get("last_name")) not in last_names(form):
        names.append("Proof of address: last name does not match the ID card.")
    points.append(point(group, "Name on document", full_name(poa), names))
    address = []
    if not norm(poa.get("address")):
        address = ["Proof of address: residential address is missing."]
    elif address_tokens(poa.get("address"), home) != address_tokens(form.get("address"), home):
        address = ["Address on the form does not match the proof of address."]
    points.append(point(group, "Address", poa.get("address"), address))
    points.append(point(group, "Country", poa.get("country"), [] if country(poa.get("country")) == home else
                        ["Proof of address: it must be for your current country of residence."]))
    issued = parse_date(poa.get("issue_date"))
    dated, shown = [], f"{nice_date(poa.get('issue_date'))}, within 6 months"
    if not issued:
        dated, shown = ["Proof of address: issue date is missing or unreadable."], "Not found"
    elif issued > submitted:
        dated, shown = ["Proof of address: issue date is in the future."], f"{issued:%d %b %Y}, in the future"
    elif issued < months_before(submitted, 6):
        dated, shown = ["Proof of address: it is older than 6 months."], f"{issued:%d %b %Y}, older than 6 months"
    points.append(point(group, "Issue date", shown, dated))

    # ---- form compared with the ID ----
    group = "Your details compared with the ID"
    points.append(point(group, "First name", form.get("first_name"),
                        [] if first_name_matches(form.get("first_name"), identity, form)
                        else ["First name on the form does not match the ID card."]))
    points.append(point(group, "Last name", form.get("last_name"),
                        [] if norm(identity.get("last_name")) in last_names(form)
                        else ["Last name on the form does not match the ID card."]))
    points.append(point(group, "Middle name", str(identity.get("middle_name") or "").strip() or "None on the ID",
                        info=True))
    same_dob = parse_date(identity.get("dob")) is not None and parse_date(identity.get("dob")) == parse_date(form.get("dob"))
    points.append(point(group, "Date of birth", nice_date(form.get("dob")),
                        [] if same_dob else ["Date of birth on the form does not match the ID card."]))
    return points


def reasons_from(points: list) -> list:
    return [problem for item in points for problem in item["problems"]]


def evaluate(form: dict, identity: dict, poa: dict, submitted: date) -> list:
    """Return the list of rejection reasons. An empty list means approved."""
    return reasons_from(checks(form, identity, poa, submitted))
