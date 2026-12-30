"""Server-rendered HTML. Every value from a user goes through e()."""
from html import escape as e
from urllib.parse import quote

from . import llm, samples

CSS = """
:root{--bg:#f3f5fa;--card:#fff;--ink:#141b2d;--muted:#5f6b84;--line:#e3e7f0;--brand:#3346d3;--brand2:#1b2460;--ok:#157a48;--okbg:#e5f5ec;--bad:#b42318;--badbg:#fdeceb;--warn:#8a5a00;--warnbg:#fff4dc}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif}
header{background:linear-gradient(120deg,var(--brand2),var(--brand));color:#fff;padding:22px 16px 58px}header .in,main{max-width:1040px;margin:0 auto}
header h1{margin:0;font-size:26px}header p{margin:4px 0 0;opacity:.85}main{margin-top:-40px;padding:0 16px 40px}
h2{font-size:17px;margin:0 0 12px}h3{font-size:14px;margin:0 0 6px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}a{color:var(--brand)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px;margin-bottom:16px;box-shadow:0 4px 18px rgba(20,27,45,.06)}
.muted{color:var(--muted)}label{display:block;font-weight:600;margin-top:12px}
input,textarea{width:100%;padding:10px;border:1px solid var(--line);border-radius:8px;font:inherit;margin-top:4px;background:#fff}
input:focus,textarea:focus{outline:2px solid var(--brand);border-color:transparent}
input[type=checkbox]{width:auto;margin-right:8px}input[type=file]{border-style:dashed;padding:14px;background:#f8f9fe}
button{background:var(--brand);color:#fff;border:0;border-radius:8px;padding:11px 20px;font:inherit;font-weight:600;cursor:pointer;margin-top:16px}
.btn{display:inline-block;border-radius:8px;padding:5px 12px;text-decoration:none;font-weight:600;border:1px solid var(--line);margin:0 6px 6px 0}.wa{background:#1f9d55;color:#fff;border-color:#1f9d55}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:0 16px}
.steps{display:flex;gap:8px;flex-wrap:wrap}.step{flex:1;min-width:150px;border-top:4px solid var(--line);padding-top:8px;color:var(--muted);font-weight:600}.step.on{border-color:var(--brand);color:var(--ink)}
.result{display:flex;gap:20px;align-items:center;flex-wrap:wrap}
.ring{width:108px;height:108px;border-radius:50%;display:grid;place-items:center;flex:none}.ring div{width:82px;height:82px;border-radius:50%;background:#fff;display:grid;place-items:center;font-size:20px;font-weight:700}
.badge{display:inline-block;border-radius:99px;padding:2px 12px;font-size:13px;font-weight:700}.onboarded{background:var(--okbg);color:var(--ok)}.rejected{background:var(--badbg);color:var(--bad)}.invited{background:var(--warnbg);color:var(--warn)}
.sections{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:16px;margin-bottom:16px}.sections .card{margin:0}
.row{display:flex;gap:10px;padding:9px 0;border-top:1px solid var(--line)}.mark{flex:none;width:22px;height:22px;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:13px}
.p .mark{background:var(--okbg);color:var(--ok)}.f .mark{background:var(--badbg);color:var(--bad)}.i .mark{background:#eef0f6;color:var(--muted)}
.row b{display:block;font-size:13px;color:var(--muted)}.row span.v{overflow-wrap:anywhere}.why{color:var(--bad);font-size:13px}
.alert{border-left:5px solid var(--bad)}.warn{border-left:5px solid var(--warn)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:16px}.stats .card{margin:0}.stats strong{display:block;font-size:28px}
.partner{border-top:1px solid var(--line);padding:14px 0}.top{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
details summary{cursor:pointer;font-weight:600;margin:6px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.45 ui-monospace,Consolas,monospace}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:8px;border-bottom:1px solid var(--line)}
#log{max-height:300px;overflow-y:auto;display:flex;flex-direction:column;gap:8px}.msg{padding:9px 12px;border-radius:12px;white-space:pre-wrap;max-width:85%}.bot{background:#eef0fb;align-self:flex-start}.me{background:var(--brand);color:#fff;align-self:flex-end}
.chips button{background:#fff;color:var(--brand);border:1px solid var(--line);padding:6px 12px;margin:10px 6px 0 0;font-size:13px}
.ask{display:flex;gap:8px;margin-top:10px}.ask input{margin:0}.ask button{margin:0}
#wait{position:fixed;inset:0;background:rgba(15,20,48,.82);display:none;place-items:center;padding:16px;z-index:9}#wait .card{width:min(420px,100%)}
.spin{width:44px;height:44px;border:5px solid var(--line);border-top-color:var(--brand);border-radius:50%;animation:s 1s linear infinite;margin:0 auto 12px}@keyframes s{to{transform:rotate(360deg)}}
#wait li{color:var(--muted);margin:4px 0}#wait li.now{color:var(--ink);font-weight:700}
header .in{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
.nav{display:flex;gap:8px;align-items:center}.nav a,.nav button{color:#fff;border:1px solid rgba(255,255,255,.55);background:transparent;border-radius:8px;padding:8px 14px;text-decoration:none;font-weight:600;margin:0}
body.client{font-size:17px}body.client header h1{font-size:clamp(30px,5vw,44px);line-height:1.15}body.client header p{font-size:19px}
body.client h2{font-size:24px}body.client label{font-size:17px}body.client input,body.client textarea{padding:14px;font-size:17px}
body.client button[data-big]{width:100%;font-size:20px;padding:17px}
.how{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-bottom:16px}.how .card{margin:0}.how strong{display:block;font-size:20px}
.login{max-width:420px;margin:0 auto}.scroll{overflow-x:auto}td{vertical-align:top}
"""

# The short pause lets the partner see what is being checked.
SUBMIT_JS = """
document.getElementById('apply').addEventListener('submit',function(ev){
ev.preventDefault();var f=this,w=document.getElementById('wait'),li=w.querySelectorAll('li'),i=0;
w.style.display='grid';li[0].className='now';
var t=setInterval(function(){i++;if(i<li.length){li[i-1].className='';li[i].className='now'}else{clearInterval(t);f.submit()}},900)});
"""

CHAT_JS = """
var log=document.getElementById('log'),box=document.getElementById('q');
function say(text,who){var d=document.createElement('div');d.className='msg '+who;d.textContent=text;log.appendChild(d);log.scrollTop=log.scrollHeight;return d}
function ask(text){text=text.trim();if(!text)return;say(text,'me');box.value='';var wait=say('Typing...','bot');
fetch(location.pathname+'/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:text})})
.then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(d){wait.textContent=d.answer}).catch(function(){wait.textContent='Sorry, I could not answer. Please try again later.'})}
document.getElementById('chat').addEventListener('submit',function(ev){ev.preventDefault();ask(box.value)});
document.querySelectorAll('.chips button').forEach(function(b){b.addEventListener('click',function(){ask(b.textContent)})});
"""


ADMIN_LINK = '<a href="/admin">Admin login</a>'


def page(title: str, heading: str, subtitle: str, body: str, nav: str = "", kind: str = "") -> str:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="robots" content="noindex"><meta name="referrer" content="same-origin">'
            f'<title>{e(title)}</title><style>{CSS}</style></head><body class="{kind}">'
            f'<header><div class="in"><div><h1>{e(heading)}</h1><p>{e(subtitle)}</p></div><nav class="nav">{nav}</nav></div></header>'
            f'<main>{body}</main></body></html>')


def home() -> str:
    how = "".join(f'<div class="card"><strong>{title}</strong><span class="muted">{text}</span></div>' for title, text in (
        ("1. Enter your details", "Name, date of birth and address"),
        ("2. Upload two documents", "Your ID and a proof of address"),
        ("3. Get your result", "Each checked point, straight away")))
    body = (f'<div class="how">{how}</div>' + application_form("/apply", contact=True)
            + '<p class="muted">Demonstration only. Use made-up documents. <a href="/samples">Get sample documents</a></p>')
    return page("Become our partner", "Become our partner", "Upload your documents and get verified.",
                body, ADMIN_LINK, "client")


def login(error: str = "") -> str:
    warn = f'<p class="why" role="alert">{e(error)}</p>' if error else ""
    return page("Admin login", "Admin login", "For the onboarding team only.",
                f"""<form class="card login" method="post" action="/admin/login">{warn}
<label>Username<input name="username" required autocomplete="username" maxlength="60"></label>
<label>Password<input type="password" name="password" required autocomplete="current-password" maxlength="200"></label>
<button>Log in</button></form>""", '<a href="/">Partner page</a>')


def message(title: str, text: str) -> str:
    return page(title, title, "", f'<div class="card warn"><p>{e(text)}</p></div>')


def score(points: list) -> tuple:
    counted = [p for p in points if p["ok"] is not None]
    return sum(1 for p in counted if p["ok"]), len(counted)


def report(points: list) -> str:
    groups: dict = {}
    for item in points:
        groups.setdefault(item["group"], []).append(item)
    cards = ""
    for name, items in groups.items():
        passed, total = score(items)
        rows = ""
        for item in items:
            css, mark = {True: ("p", "&#10003;"), False: ("f", "&#10005;"), None: ("i", "i")}[item["ok"]]
            word = {True: "Passed", False: "Failed", None: "Note"}[item["ok"]]
            why = "".join(f'<div class="why">{e(x)}</div>' for x in item["problems"])
            rows += (f'<div class="row {css}"><span class="mark" title="{word}" aria-label="{word}">{mark}</span>'
                     f'<div><b>{e(item["label"])}</b><span class="v">{e(item["value"])}</span>{why}</div></div>')
        count = f"{passed} of {total} passed" if total else "For information"
        cards += f'<section class="card"><h3>{e(name)}</h3><p class="muted">{count}</p>{rows}</section>'
    return f'<div class="sections">{cards}</div>'


def stepper(active: int) -> str:
    names = ["1. Submit documents", "2. Verification", "3. Result"]
    return '<div class="card steps">' + "".join(
        f'<div class="step{" on" if i < active else ""}">{n}</div>' for i, n in enumerate(names)) + "</div>"


def result_card(record: dict) -> str:
    points = record.get("report", [])
    passed, total = score(points)
    good = record["status"] == "onboarded"
    color = "var(--ok)" if good else "var(--bad)"
    angle = round(360 * passed / total) if total else 0
    title = "Passed" if good else "Not approved yet"
    text = (f"Thank you, {e(record['name'])}. Your documents were accepted and you are now our partner." if good
            else "Please see the failed points, correct them and submit again below.")
    reasons = "" if good else "<ul>" + "".join(f"<li>{e(r)}</li>" for r in record["reasons"]) + "</ul>"
    return (f'<div class="card result"><div class="ring" style="background:conic-gradient({color} {angle}deg,var(--line) 0)">'
            f'<div>{passed}/{total}</div></div><div style="flex:1;min-width:220px">'
            f'<span class="badge {record["status"]}">{title}</span><p>{text}</p>{reasons}</div></div>')


def chat_box() -> str:
    return f"""<div class="card"><h2>Questions? Ask here</h2><div id="log" aria-live="polite">
<div class="msg bot">Hello. Ask me about your result or which documents we accept.</div></div>
<div class="chips"><button type="button">Why was I rejected?</button><button type="button">Which ID is accepted?</button>
<button type="button">Which address proof is accepted?</button></div>
<form id="chat" class="ask"><input id="q" maxlength="300" placeholder="Type your question" aria-label="Your question"><button>Send</button></form>
</div><script>{CHAT_JS}</script>"""


def application_form(action: str = "", contact: bool = False) -> str:
    steps = "".join(f"<li>{s}</li>" for s in ["Uploading your files", "Checking authenticity", "Reading your ID",
                                              "Reading your proof of address", "Comparing and applying the rules"])
    extra = ("""<div><label>Email<input type="email" name="email" required maxlength="120"></label></div>
<div><label>WhatsApp number (optional)<input name="phone" maxlength="20" placeholder="Country code and number"></label></div>"""
             if contact else "")
    target = f' action="{action}"' if action else ""
    ai_note = " using an AI service" if llm.provider() else ""
    return f"""<form id="apply" class="card" method="post"{target} enctype="multipart/form-data"><h2>Your details and documents</h2>
<div class="grid">{extra}<div><label>First name<input name="first_name" required maxlength="60"></label></div>
<div><label>Middle name (optional)<input name="middle_name" maxlength="60"></label></div>
<div><label>Last name (surname)<input name="last_name" required maxlength="60"></label></div>
<div><label>Spouse name (optional)<input name="spouse_name" maxlength="60"></label></div>
<div><label>Date of birth<input type="date" name="dob" required></label></div>
<div><label>Country of residence<input name="country" required maxlength="60" list="countries"></label></div></div>
<datalist id="countries"><option>India</option><option>United Arab Emirates</option></datalist>
<label>Residential address<textarea name="address" rows="3" required maxlength="300"></textarea></label>
<div class="grid"><div><label>ID document<input type="file" name="id_file" required accept=".pdf,.jpg,.jpeg,.png"></label>
<p class="muted">Passport, Aadhaar, PAN, driving licence, residence or identity card. PDF, JPG or PNG, up to 2 MB.</p></div>
<div><label>Proof of address<input type="file" name="poa_file" required accept=".pdf,.jpg,.jpeg,.png"></label>
<p class="muted">Utility bill, insurance or statement from the last 6 months. No mobile bills. Up to 2 MB.</p></div></div>
<label><input type="checkbox" name="consent" value="yes" required>I agree that my details and documents are checked for onboarding{ai_note}, and that the result is saved.</label>
<button data-big>Submit for verification</button></form>
<div id="wait" role="status"><div class="card"><div class="spin"></div><h2>Verifying, please wait</h2><ul>{steps}</ul></div></div>
<script>{SUBMIT_JS}</script>"""


def partner(record: dict) -> str:
    status = record["status"]
    body = stepper(1 if status == "invited" else 3)
    if status == "onboarded":
        heading = "Onboarded"
        body += result_card(record) + report(record.get("report", [])) + chat_box()
    elif status == "rejected":
        heading = "Partner application"
        body += result_card(record) + report(record.get("report", [])) + chat_box() + application_form()
    else:
        heading = "Partner application"
        body += application_form() + chat_box()
    return page(heading, heading, f"Hello {record['name']}. The name on your ID is the one we record.", body,
                '<a href="/">Home</a>', "client")


def whatsapp_link(record: dict) -> str:
    text = f"Hello {record['name']}, please complete your partner onboarding here: {record['link']}"
    return f"https://wa.me/{record.get('phone', '')}?text={quote(text)}"


def document_type(item: dict, group: str) -> str:
    return next((p["value"] for p in item.get("report", [])
                 if p["group"] == group and p["label"] == "Document type"), "-")


def admin(invites: list, notifications: list, outbox: list, persistent: bool, ai: bool) -> str:
    warning = "" if persistent else ('<div class="card warn">Data is kept in memory only and can disappear, '
                                     'especially on Vercel. Connect Upstash Redis before a demo.</div>')
    count = lambda status: sum(1 for i in invites if i["status"] == status)
    sent = sum(1 for i in invites if i["attempts"])
    stats = "".join(f'<div class="card"><span class="muted">{label}</span><strong>{number}</strong></div>'
                    for label, number in (("Total partners", len(invites)), ("Submitted documents", sent),
                                          ("Waiting", count("invited")), ("Onboarded", count("onboarded")),
                                          ("Rejected", count("rejected"))))
    rows = reports = ""
    for item in invites:
        points = item.get("report", [])
        passed, total = score(points)
        word = {"invited": "Waiting", "onboarded": "Onboarded", "rejected": "Rejected"}[item["status"]]
        source = "Applied on website" if item.get("source") == "self" else "Invited"
        rows += (f'<tr><td><b>{e(item["name"])}</b><div class="muted">{e(item["email"])}<br>{source}</div></td>'
                 f'<td>{e(item.get("submitted_at", "Not yet"))}<div class="muted">attempts: {item["attempts"]}</div></td>'
                 f'<td>ID: {e(document_type(item, "ID document"))}<br>Address: {e(document_type(item, "Proof of address"))}</td>'
                 f'<td>{f"{passed}/{total}" if total else "-"}</td>'
                 f'<td><span class="badge {item["status"]}">{word}</span></td>'
                 f'<td><a class="btn wa" target="_blank" rel="noopener noreferrer" href="{e(whatsapp_link(item))}">WhatsApp</a>'
                 f'<a class="btn" href="{e(item["link"])}">Open</a></td></tr>')
        if points:
            internal = "".join(f'<div class="why">{e(x)}</div>' for x in item.get("internal", []))
            reports += (f'<details><summary>{e(item["name"])}: {word} ({passed}/{total})</summary>'
                        f'{internal}{report(points)}</details>')
    table = (f'<div class="scroll"><table><tr><th>Partner</th><th>Submitted</th><th>Documents</th><th>Score</th>'
             f'<th>Result</th><th>Actions</th></tr>{rows}</table></div>') if rows else '<p class="muted">No partners yet.</p>'
    notes = "".join(f"<li><span class='muted'>{e(n['at'])}</span> {e(n['text'])}</li>" for n in notifications)
    mails = "".join(f"<details><summary>{e(m.get('channel', 'Email'))}: {e(m['subject'])} to {e(m['to'])} <span class='muted'>"
                    f"({e(m['status'])})</span></summary><pre>{e(m['body'])}</pre></details>" for m in outbox)
    reader = {"gemini": "Google Gemini", "azure": "Azure OpenAI"}.get(llm.provider()) if ai else "text reader for sample PDFs only"
    nav = '<a href="/">Partner page</a><form method="post" action="/admin/logout"><button>Log out</button></form>'
    return page("Admin dashboard", "Admin dashboard", f"Document reading: {reader}. Forgery check: mock.",
                f"""{warning}<div class="stats">{stats}</div>
<div class="card"><h2>Partners</h2>{table}</div>
<div class="card"><h2>Verification reports</h2>{reports or '<p class="muted">No submissions yet.</p>'}</div>
<form class="card" method="post" action="/admin/invite"><h2>Invite a partner</h2>
<div class="grid"><div><label>Name<input name="name" required maxlength="100"></label></div>
<div><label>Email<input type="email" name="email" required maxlength="120"></label></div>
<div><label>WhatsApp number (optional)<input name="phone" maxlength="20" placeholder="Country code and number"></label></div></div>
<button>Create link</button></form>
<form class="card" method="post" action="/admin/test-ai"><h2>Test the AI model</h2>
<p class="muted">Reads a fictional sample. The result appears under Notifications.</p><button>Test AI</button></form>
<div class="card" id="notifications"><h2>Notifications</h2><ul>{notes or '<li>None yet.</li>'}</ul></div>
<form class="card" method="post" action="/admin/test-message"><h2>Test email and WhatsApp</h2>
<div class="grid"><div><label>Email<input type="email" name="email" maxlength="120"></label></div>
<div><label>WhatsApp number<input name="phone" maxlength="20" placeholder="Country code and number"></label></div></div>
<button>Send test message</button><p class="muted">The result appears under Messages.</p></form>
<div class="card" id="messages"><h2>Messages</h2>{mails or '<p>None yet.</p>'}</div>""", nav)


def sample_page() -> str:
    person = "".join(f"<tr><th>{e(k.replace('_', ' ').title())}</th><td>{e(v)}</td></tr>"
                     for k, v in samples.PERSON.items())
    rows = "".join(f"<tr><td>{e(text)}</td><td><a href='/samples/{key}/id.pdf'>ID</a></td>"
                   f"<td><a href='/samples/{key}/poa.pdf'>Proof of address</a></td></tr>"
                   for key, text in samples.SCENARIOS.items())
    return page("Sample documents", "Sample documents", "All fictional.",
                f'<div class="card"><h2>Type these in the form</h2><table>{person}</table></div>'
                f'<div class="card"><h2>Upload one pair</h2><table>{rows}</table></div>')
