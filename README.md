# Partner onboarding (demo)

Invite a partner by link, check their ID card and proof of address, then onboard them or reject with reasons.

**Demo only.** Use made-up documents. The forgery check is a mock and does not detect real forgery.

## Run on Windows
Open Command Prompt inside this folder:

    py -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements-dev.txt
    copy .env.example .env

Open `.env` and set `ADMIN_KEY` to a password. Then:

    python -m pytest -q
    python -m uvicorn app.main:app --reload

Open http://127.0.0.1:8000. For `/admin`, log in with username `admin` and your `ADMIN_KEY`.

## Accepted documents
- **ID:** national identity, citizen, residency or police card, driving licence (from the country of residence), or a passport (any country).
- **Proof of address (last 6 months):** electricity, water, gas, municipality, road clearance, internet, Wi-Fi, landline and radio bills; car, home, health, property and liability insurance; bank statement, government letter, tax document, registered rental agreement. **No mobile bills.**

## Name rules
Only first name and surname must match. The middle name is optional. Names are recorded as printed on the ID, and an optional spouse name is added after the surname.

## What the partner sees
A verifying screen (with a short deliberate pause), a point-by-point report with a score, and a help chat. Aadhaar and PAN are accepted without an expiry date; only the last 4 characters of an ID number are kept.

**WhatsApp:** on `/admin`, **Send on WhatsApp** opens WhatsApp with the link ready to send. It needs the live (Vercel) address to work on a phone. There is no automatic WhatsApp bot.

## Pages
- `/` partner page: enter details and upload documents.
- `/admin` team dashboard behind a login page. Username `admin` (or `ADMIN_USER`), password `ADMIN_KEY`.
- Website applications are limited to 50 a day (`MAX_WEBSITE_PER_DAY`).

## Try it
1. `/admin`: enter a name and email, then select **Create link and send**.
2. Select **Open link**.
3. `/samples`: copy the form values and download one pair of documents.
4. Submit the form. Check the result, then the notifications and emails on `/admin`.

## Deploy to Vercel
1. Create a new GitHub repository, for example `partner-onboarding-demo`, then in this folder:

        git init
        git add .
        git commit -m "Partner onboarding demo"
        git branch -M main
        git remote add origin https://github.com/YOUR-USERNAME/partner-onboarding-demo.git
        git push -u origin main

2. Vercel: **Add New > Project**, import the repository.
3. Add environment variable `ADMIN_KEY` (a long password), then **Deploy**.
4. In the project, open **Storage** and add **Upstash Redis**. Check that `KV_REST_API_URL` and `KV_REST_API_TOKEN`
   (or the `UPSTASH_REDIS_REST_` pair) appear in the environment variables, then **Redeploy**.
5. Open `https://YOUR-PROJECT.vercel.app/health`. It should show `"storage":"redis"`.

Use the main production address, not the long per-deployment address (that one can ask viewers to sign in).

## Optional
- **Email and WhatsApp:** see below.
- **AI reading with Google Gemini:** see below.

## Turn on Google Gemini
1. Create a key in Google AI Studio (https://aistudio.google.com).
2. Put it in `.env` as `GEMINI_API_KEY=...` and, for the live site, add the same variable in Vercel. Then redeploy.
3. Test it on your laptop: `python check_ai.py`. It sends the two pictures in `sample_images/` and prints what was read.
4. `/health` shows `"ai":"gemini"` when the key is picked up.

Free-tier content may be used by Google to improve its products. **Use made-up documents only.**
If the model name stops working, set `GEMINI_MODEL` to a current one.

## Turn on email (Gmail)
1. Turn on 2-Step Verification on your Google account, then create an app password at https://myaccount.google.com/apppasswords.
2. Set `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER=you@gmail.com`, `SMTP_PASSWORD=` the 16 letters without spaces.

## Turn on automatic WhatsApp (Twilio Sandbox, for demos)
1. Create a Twilio account and open the WhatsApp Sandbox.
2. On each receiving phone, send `join <your code>` to +1 415 523 8886. This lasts 3 days.
3. Set `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN`.

Free-form messages only reach a phone that messaged the Sandbox in the last 24 hours. A real business
sender with approved templates is needed for live use. Add the same variables in Vercel and redeploy.
On `/admin`, use **Send test message** and read the status under **Messages**.

## Files
    app/main.py      web routes
    app/pipeline.py  LangGraph flow
    app/rules.py     business rules (change terms here)
    app/extract.py   document reading (Gemini, Azure OpenAI or text parser)
    app/llm.py       which language model is used
    app/forgery.py   MOCK authentication tool
    app/notify.py    emails and notifications
    app/storage.py   Upstash Redis or memory
    app/samples.py   fictional documents
    tests/           automated tests
