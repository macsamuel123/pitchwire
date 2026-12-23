# Run Pitchwire on your own machine

One command starts the real app (backend and dashboard) with fictional demo data. No API
keys, no accounts: `FAKE_PROVIDERS` is on, so no model is called, no email is sent and
nothing is charged.

## What you need

- Python 3.11
- Node.js 22 or newer (with npm)
- Git

## Steps

1. Fork the repo on GitHub, then clone your fork:

   ```
   git clone https://github.com/<you>/pitchwire.git
   cd pitchwire
   ```

2. Install the dependencies once. A virtual environment keeps them separate:

   ```
   python -m venv .venv
   ```

   Activate it: `.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on macOS
   and Linux. Then:

   ```
   pip install -r backend/requirements.txt
   npm ci --prefix frontend
   ```

3. Start the demo:

   ```
   python scripts/demo.py
   ```

   (or `make demo` where `make` is installed). Open http://localhost:3000 and sign in with
   `maya@harborline.example` / `harborline-demo` (a fictional demo account the script creates).

   Ports in use? `python scripts/demo.py --backend-port 8010 --frontend-port 3010`.

4. Stop it with Ctrl+C. Each start begins from fresh demo data; add `--keep` to carry on
   where you left off.

## What's in the demo

The fictional consultancy **Harborline Analytics** (operations analytics for distributors),
with:

- 14 leads from job postings across every signal category: drafts to review, approved,
  sent and one rejected, each with a written pitch and a verified contact
- 7 postings the noise gate kept out, with the reason for each
- 4 sent emails, 2 follow-ups waiting for approval, an interested reply and an out-of-office
- a content calendar with approved headlines, a written blog post with its automatic check,
  a social post and a narration script, and 2 suggested topics

Everything you click runs the real code. Sending, publishing and posting go to fakes, so try
anything. Every company, person and address is invented (`*.example`).

## Use it for real

Copy `config.demo/` to your own git-ignored folder (for example `config.acme/`), edit it for
your business (see [CONFIGURING.md](CONFIGURING.md)), set the keys in `.env.example`, and
follow [DEPLOY_YOUR_OWN.md](DEPLOY_YOUR_OWN.md) to put your own copy online with your
brand and your team's logins.
