# Launch Pitchwire as a hosted service

This guide turns your own deployment into a service other companies can sign up for. Each
company that signs up gets a **private workspace**: its own brand, case studies, targeting,
API keys, mailbox, leads and spending caps. No workspace can see another's data.

If you only want Pitchwire for your own company, follow
[DEPLOY_YOUR_OWN.md](DEPLOY_YOUR_OWN.md) and stop there. Sign-up stays invite-only.

## What you need first

- A working deployment from [DEPLOY_YOUR_OWN.md](DEPLOY_YOUR_OWN.md): backend on Fly.io,
  dashboard on Vercel, database on Neon. Your own account owns **workspace 1**.
- `SECRETS_KEY` set on the backend (step 3 of that guide). Without it, nobody can save API keys
  or a mailbox in Settings → Connections.
- A domain you control, so confirmation emails come from your own address.

Type every key and secret below only into Vercel, Fly or your own terminal. Never paste them
into a chat, an issue or a commit.

## 1. Confirmation emails (Resend)

Open sign-up refuses to start without this, so every new address is confirmed before it can
sign in.

1. Create a free account at [resend.com](https://resend.com).
2. **Domains → Add domain**, use a subdomain such as `mail.yourdomain.com`, and add the DNS
   records Resend shows (SPF, DKIM). Wait until it says **Verified**.
3. **API Keys → Create**, with "Sending access" only.
4. In Vercel, add:

   | Name | Value |
   |---|---|
   | `RESEND_API_KEY` | the key from step 3 |
   | `EMAIL_FROM` | for example `Pitchwire <no-reply@mail.yourdomain.com>` |

Once these are set, new email sign-ups get a link that works for one hour. Teammates an owner
adds in Settings → Team skip the email, because the owner vouches for them.

## 2. Sign in with Google (optional)

1. In [Google Cloud Console](https://console.cloud.google.com), create a project, then
   **APIs & Services → OAuth consent screen**: choose **External**, and add your app name, support
   email, and the links to your `/privacy` and `/terms` pages.
2. **Credentials → Create credentials → OAuth client ID → Web application**.
   - Authorised JavaScript origin: your dashboard address, e.g. `https://app.yourdomain.com`
   - Authorised redirect URI: `https://app.yourdomain.com/api/auth/callback/google`
3. In Vercel, add `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.

"Continue with Google" then appears on the sign-in and sign-up pages. Google addresses are
already confirmed, so they skip the email step.

## 3. Your Privacy Policy and Terms

`/privacy` and `/terms` are public pages, linked from the landing page and the sign-up form.
They start as a **template** written to match what Pitchwire does, with a notice at the top
saying so. They are not legal advice.

1. Have both pages reviewed for where you and your customers are. The text is in
   `frontend/lib/legal.ts`.
2. In Vercel, add:

   | Name | Value |
   |---|---|
   | `LEGAL_OPERATOR_NAME` | your company's legal name |
   | `LEGAL_CONTACT_EMAIL` | where people send privacy and deletion requests |
   | `LEGAL_REVIEWED` | `true`, once the text has been reviewed (this removes the template notice) |

## 4. Open sign-up

1. If Vercel **Password Protection** is on for the dashboard, turn it off for Production.
   Otherwise visitors can't reach the sign-up page.
2. In Vercel, add `OPEN_SIGNUP=true` and redeploy.
3. On the backend, turn on the schedule if you haven't:
   `fly secrets set SCHEDULER_ENABLED=true`. Scheduled searches, follow-ups, inbox checks and
   content drafts then run for every workspace that has finished its setup wizard. Each one runs
   on that workspace's keys and caps, and one workspace's failure never stops the others.

## 5. Test it before you tell anyone

Use a second email address that has never signed in.

1. Signed out, open your dashboard and click **Create an account**.
2. Check that the confirmation email arrives and that its link signs you in and opens the
   **setup wizard**.
3. Finish the wizard with fake details. Then check that the new workspace shows none of
   workspace 1's leads, case studies or settings, and that Settings → Connections is empty.
4. In the new workspace, try a search without saving any keys. It should find nothing because no
   keys are set, and it must **not** use your own keys. Only workspace 1 can fall back to the
   keys set on the server.
5. Create an invite link in the new workspace and sign up through it with a third address.
   That person should join the new workspace, not get one of their own.
6. If you set up Google, repeat step 1 with **Continue with Google**.

## What each new customer brings

Every workspace brings its own:

- **AI key:** Anthropic (required for drafting); OpenAI is optional (matching falls back to tags).
- **Job board keys:** at least one of Adzuna, TheirStack, SerpApi or JSearch.
- **Mailbox:** SMTP (to send) and IMAP (to read replies). Ideally use a separate, warmed-up
  sending domain with SPF, DKIM and DMARC.
- **Optional:** contact lookup (Hunter or Apollo), publishing, social posting, narration.

They pay those providers directly. You pay only for hosting, the database and Resend.

## Running the service

- **Costs per workspace:** `MAX_COST_PER_RUN_USD`, `MAX_COST_PER_DAY_USD` and the paid-API caps
  apply to each workspace separately, against its own usage.
- **Compliance stays on:** every send still needs a person's approval and must pass the
  CASL, CAN-SPAM and GDPR rules in `compliance.yaml`. Workspaces can't turn this off.
- **Deleting a workspace:** when someone asks for deletion, delete their row in the
  `workspaces` table (every row of their data goes with it), then delete their accounts in the
  auth database's `user` table.
- **Empty workspaces:** if creating an account fails partway (for example, the email is already
  taken), an unused workspace can be left behind. It never runs anything, because the schedule
  skips workspaces that haven't finished setup.
- **Closing sign-up again:** set `OPEN_SIGNUP` back to empty and redeploy. Existing workspaces
  keep working, and new people can join only through invite links.
