# Configuring Pitchwire for your firm

Everything specific to one firm lives in a config folder. The code never names a company, a niche, a keyword, a case study or a law; it reads them from here. To set Pitchwire up for your firm:

1. Copy the demo: `cp -r config.demo config.yourfirm`. Every folder named `config.*` except the demo is git-ignored, so your real config never reaches the repo.
2. Edit the five files below.
3. Point the app at it: `export CONSULTANCY_CONFIG=config.yourfirm` (relative paths resolve against the repo root).
4. Check it: `make config-check`. Every error names the file and the field.
5. Load your case studies: `make seed`.

The app refuses to start with a missing or invalid config. There are no defaults for your company name, sender identity or region.

| File | What it holds |
|---|---|
| `company.yaml` | Who you are, who sends the email, your tone, follow-up timing |
| `case_studies.json` | Your past work, matched to each lead and cited in pitches |
| `signals.yaml` | What a buying signal looks like, how to search, what to filter out, the research agent |
| `scoring.yaml` | How leads are scored and tiered |
| `compliance.yaml` | Email law by region, the footer, and which providers may see contact data |

Conventions: keys are `snake_case`; signal keys are `UPPER_SNAKE`; region keys are upper-case (`CA`, `US`, `EU`); countries are ISO 3166-1 alpha-2 (`CA`, `DE`); colours are tokens from `shared/color-tokens.json`.

---

## company.yaml

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | Your firm's name, used in prompts, the deck and the email footer. |
| `tagline` | no | One line on what you do; given to the pitch writer. |
| `website` | no | Your site; mentioned in pitches. |
| `booking_url` | no | A booking link (Cal.com, Calendly, …) offered in a drafted reply to a warm lead (M67). Empty: the reply proposes times in words instead. |
| `sender` | yes | Who the email comes from: `name`, `email` and `postal_address`. Anti-spam laws require a real postal address. |
| `services` | no | A list of what you sell; the pitch picks the relevant ones. |
| `tone` | no | How your emails should sound, in plain words. |
| `call_to_action` | no | The ask every pitch ends with, in your words (for example "a free 30-day pilot on one site"). Empty uses the built-in ask: a walkthrough of relevant past work. |
| `region` | yes | Your own region key (for example `CA`). The sender's region rules always apply. |
| `banned_strings` | no | Terms that must never appear in tracked files (for example a former employer's name). Keep real terms out of the repo; use the `BANNED_STRINGS` env var or a git-ignored `.banned-strings` file for those. |
| `matching` | no | `top_n`: how many case studies to match to each lead (default 3). |
| `outreach` | no | Follow-up settings, below. |
| `content` | no | The content calendar, below. Off unless you turn it on. |

`outreach`:

| Field | Default | Meaning |
|---|---|---|
| `followups` | `[]` | Up to three steps after the first email. Each step has `after_business_days` (1–30), counted from the previous email, and optionally `link` (an `https://` URL added to the end of that follow-up exactly as written, such as a demo video) with `link_note` (what the link is, so the email can refer to it). Empty means no follow-ups. |
| `require_approval` | `true` | `true`: each follow-up is drafted when due and waits in the queue for a person. `false`: it is sent when due (still through the compliance gate). |
| `out_of_office_delay_business_days` | `5` | An automatic out-of-office reply holds the next follow-up this many business days (1–30). |
| `max_followup_days` | `null` (off) | Stop chasing a lead this many calendar days after the first email when it still hasn't replied, and mark it `no_reply`. `null` means no ceiling — only the configured `followups` bound the sequence. The reply, bounce and suppression stops take precedence. |

Any reply, bounce or unsubscribe stops a lead's sequence for good.

`content` (M24):

| Field | Default | Meaning |
|---|---|---|
| `enabled` | `false` | `true` turns on the Content page and the scheduled drafts. |
| `cadence_days` | `7` | A new draft is due this many days (1–60) after the newest post that wasn't rejected. |
| `audience` | `""` | Who the posts are for, in plain words. |
| `topics` | `[]` | The topics to write about, used least recently first. At least one is required when `enabled` is `true`. |
| `length_words` | `700` | Rough length of each post (200–2000). |
| `publish` | off | Where approved posts go live, below. |
| `verify` | `true` | A second model pass lists unsupported claims, possibly invented customers and overpromises in each new draft, shown next to the text. It never blocks approval. |
| `research` | off | Topic proposals from web searches, below. |
| `social` | off | Social posts made from approved blog posts, below. |
| `media` | off | Narration and a simple video for approved blog posts, below. |
| `require_plan_approval` | `true` | The schedule writes only calendar slots whose date and headline a person approved ("Plan next posts" proposes them). `false`: a draft on the next topic whenever `cadence_days` have passed. |

Every draft waits for a person. Editing a post sends it back for review, and a post that contains any of `banned_strings` can't be approved until they are removed.

`content.research` (M26):

| Field | Default | Meaning |
|---|---|---|
| `enabled` | `false` | `true` shows "Suggest topics" on the Content page. Needs `SERPAPI_KEY`. |
| `queries` | `[]` | Up to five web searches about your market and competitors. Required when enabled. |
| `proposals_per_run` | `5` | How many topics one run may suggest (1–10). |

Search results are only read, never followed as instructions, and every proposal waits for a person: accepted topics join the rotation after the configured `topics`.

`content.social` (M28):

| Field | Default | Meaning |
|---|---|---|
| `enabled` | `false` | `true` shows "Make a social post" on approved blog posts. |
| `platforms` | `[]` | Any of `linkedin`, `facebook`, `twitter` (X), `bluesky`, `threads`. Required when enabled. With `twitter`, posts are limited to 280 characters. |

Posting goes through Ayrshare: the company links its accounts in Ayrshare, `AYRSHARE_API_KEY` (and on business plans `AYRSHARE_PROFILE_KEY`) is set, and `ayrshare` is listed under `allowed_providers.publishing`. A social post is approved separately from its blog post, can't be approved while it has banned strings or is too long, and is posted once (a failed post can be retried; a timeout tells you to check the networks first). The blog's live link is added exactly as published.

Upload-Post (M51) is the other posting service, for posting to a person's own LinkedIn profile. Save its key, the Upload-Post profile name and, optionally, a LinkedIn page ID in Settings → Connections (or `UPLOAD_POST_API_KEY`, `UPLOAD_POST_USER`, `UPLOAD_POST_LINKEDIN_PAGE_ID`), and list `upload_post` under `allowed_providers.publishing`. Once its key is set, posts go through Upload-Post instead of Ayrshare: to the profile owner's own LinkedIn, or to the company page when a page ID is set.

`content.media` (M29):

| Field | Default | Meaning |
|---|---|---|
| `enabled` | `false` | `true` shows "Make narration" on approved blog posts. |
| `voice_id` | `""` | The ElevenLabs voice to use. Required when enabled. |
| `model_id` | `""` | The ElevenLabs model (for example `eleven_multilingual_v2`). Required when enabled. |
| `words` | `180` | Rough length of the narration script (60–400 words, about a minute at 180). |

Steps, each approved by a person: the model writes a script; you edit and approve it (no audio is paid for before this); "Make audio and video" creates the narration with ElevenLabs and builds an MP4 locally (a title card with the narration, using ffmpeg); you watch it and approve the final video, then download it. Editing the script clears the audio and video. Needs `ELEVENLABS_API_KEY` and `elevenlabs` under `allowed_providers.media`.

`content.publish` (M25):

| Field | Default | Meaning |
|---|---|---|
| `enabled` | `false` | `true` shows Publish and Unpublish on approved posts. |
| `table` | `blog_posts` | The table in the site's database that posts are written to (lower-case letters, digits and `_`). |
| `url_template` | `""` | Where a published post can be read, with `{slug}` (for example `https://example.com/blog/{slug}`). |

The connection string is the `PUBLISH_DATABASE_URL` secret, and `postgres` must be listed under `allowed_providers.publishing` in `compliance.yaml`. Create the table once with `docs/publish_table.sql` (in Supabase: SQL Editor, paste, Run). Publishing twice changes nothing; Unpublish deletes the row. If a live post is edited, the site keeps showing the last published version until the post is approved and published again.

### `brand` (optional)

How the dashboard and pitch decks look. Usually set in Settings → Brand or the setup wizard.

| Key | Meaning |
|---|---|
| `app_name` | Product name in the sidebar, browser tab and decks (default `Pitchwire`, 40 characters max) |
| `logo_url` | A PNG, JPEG, WebP or SVG data URL under about 1 MB, or an https URL; empty for the initial-letter badge |
| `accent` | A colour token from `shared/color-tokens.json` (default `blue`) |

## Settings saved in the dashboard

Brand, company, targeting and scoring can also be edited in Settings (or the setup wizard).
Saved sections are stored in the database and laid over these files when the app starts; the
result is checked exactly like the files, so a save that would break the config is refused.
Compliance can only be changed in `compliance.yaml`.

- `python -m cli.settings export --out my-config` writes all five files with the saved settings applied.
- `python -m cli.settings reset company` forgets one saved section, so the file's values apply again.

## case_studies.json

A JSON list. Each case study:

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | A unique string; the research agent and the matcher refer to it. |
| `title` | yes | One line, ideally with the result in it. |
| `client` | no | Who it was for (anonymise if you must). |
| `industry` | no | The client's industry. |
| `challenge` | no | The problem before you started. |
| `solution` | no | What you did. |
| `outcome` | no | The measurable result. The pitch quotes this, so make it concrete. |
| `tags` | no | Words used to match leads when embeddings are off. |
| `signal_match` | no | Signal keys (from `signals.yaml`) this work is evidence for. |
| `url` | no | A public link to the write-up. |

With `OPENAI_API_KEY` set, leads are matched by embeddings; otherwise by tags and `signal_match`. If you have no case studies yet, keep the list empty: the pitch then speaks to the problem and never invents a client.

## signals.yaml

| Field | Required | Meaning |
|---|---|---|
| `categories` | yes | Your buying-signal categories. Each has a `key` (`UPPER_SNAKE`), a `label`, a `color` token and `keywords`. A posting whose text contains a category's keyword (whole words) gets that category. |
| `fallback_category` | yes | The key used when no category matches. Must be one of `categories`. |
| `technologies` | no | Tools to pick out of postings (shown on the lead and given to the pitch). |
| `job_titles` | yes | The titles to search job boards for. Each title is searched in each region. |
| `keywords` | no | Words that make a posting relevant to your niche. |
| `relevance` | no | `min_description_matches`: how many of `keywords` a posting must contain to be kept (default 1). `require_title_and_keywords` (default false): when true, a job-title match is kept only if the posting also has that many keywords, so a matching role at an off-niche employer is dropped. |
| `search` | yes | Where and how to search, below. |
| `excluded_companies` | no | Never become leads (your own firm, existing clients). |
| `competitors` | no | Never become leads. |
| `noise_gate` | no | Filters for recruiters and agencies, below. |
| `research` | no | The research agent, below. |

`search`:

| Field | Meaning |
|---|---|
| `regions` | A list of places, each with `country` (an ISO code) and `location` (a city or area). |
| `max_age_days` | Ignore postings older than this. |
| `results_per_query` | How many postings to ask each job board for per query. |

`noise_gate`:

| Field | Meaning |
|---|---|
| `staffing_agencies` | Company names that are always recruiters. |
| `recruiter_terms` | Phrases that mark a posting as written by a recruiter ("our client"). |
| `domain_patterns` | Wildcard patterns for recruiter domains (`*staffing*`). |
| `llm_layer` | `enabled` and `min_confidence` (0–1): one AI check of "is this a real employer?" for postings the rules let through. |

The operator's blacklist (Settings) always applies on top of these.

`research` (the account research agent):

| Field | Default | Meaning |
|---|---|---|
| `enabled` | `false` | Turn the agent on. A brief, once run, waits for a person to approve or reject it before the pitch uses it. |
| `goal` | | The question each brief answers, in your words ("Why would this company need X right now?"). Required when enabled. |
| `tools` | all four | Which read-only tools the agent may use: `fetch_company_page` (the company's own site, or pages its search found), `search_web` (needs `SERPAPI_KEY`), `company_postings` (their postings already in the database), `case_studies` (yours). |
| `max_steps` | `6` | The most tool calls per brief (1–10). At the limit the brief is marked partial. |
| `auto_min_warmth` | none | Research runs on tap: only when someone presses **Research this company** on a lead. Set a number (1–100) to also research, by itself, any lead whose buying-signal warmth reaches it. |

Reading pages and searching also need `web` and `serpapi` on the enrichment allow-list in `compliance.yaml`. Every claim in a brief must cite a page the agent read; anything else is dropped.

`buying_signals` (optional, M49): buying events beyond job postings, shown in the Signal Feed. A company's signals add up to its warmth (0–100), and each one's weight halves every `half_life_days`.

| Field | Default | Meaning |
|---|---|---|
| `enabled` | `false` | Turn the signal sources on (the feed still shows job-posting signals either way). |
| `half_life_days` | `30` | How fast a signal fades: after this many days it counts half. |
| `max_age_days` | `14` | How far back each check looks. |
| `job_posting`, `funding`, `leadership_hire`, `tech_adoption`, `company_news`, `post_engagement` | strengths 40, 60, 50, 45, 35, 55 | Each kind takes `enabled` (default `true`) and `strength` (1–100), its weight on the day it happens. |
| `news_queries` | `[]` | Google News searches (through SerpApi, needs `SERPAPI_KEY`) for funding, new leaders and company news. The fast model picks out the company and the event from each headline. `when:7d` limits a query to the last week. |
| `form_d_keywords` | `[]` | Words searched in SEC Form D filings, which US companies file when they raise money. Free, no key. Investment funds are left out. Empty turns the SEC source off. |
| `sec_user_agent` | `""` | The SEC asks every automated client to name itself with a contact email, e.g. `"Your Co ops@yourco.com"`. Without an email the SEC source is skipped. |
| `adoption_technologies` | your `technologies` | Technologies whose new adopters count as a signal, through TheirStack company search (needs `THEIRSTACK_KEY`). |
| `max_items_per_source` | `20` | The most items one check takes from each source. |

A source without its key or settings is skipped and named in the check's result; it never stops the others. Every call is counted against the paid-API caps.

People who engaged with your posts (M51) come in through **Import post engagers** in the Signal Feed: paste a CSV with a header row (a Trigify export, or any list with name and company columns; headline, profile URL, engagement type and date are used when present). Each person becomes a `post_engagement` signal for their company. Adding one to the pipeline makes them the lead's contact, and the lead page drafts a short LinkedIn message to copy, send by hand and mark sent. Marking it sent is logged on the lead and never changes the lead's status.

To automate the import, open **Import post engagers → Automate it with Trigify** and create a webhook link, then add a "send to webhook" step to your Trigify workflow with that link. Trigify (or any service that can POST JSON) sends one engager, a list, or a list under `data`; nested fields such as `profile.full_name`, `profile.headline`, `profile.linkedin_url`, `company.name`, `reaction_type` and `post.url` are recognised. The link carries a secret, needs no API token, is shown once, is limited to 60 calls a minute and 1 MB a call, and stops working as soon as you replace it or turn it off. It needs `PUBLIC_BASE_URL` set to the backend's public address.

`routing` (optional, M55, in company.yaml): which model tier each call uses, and the security screen in front of every model.

| Field | Default | Meaning |
|---|---|---|
| `long_input_chars` | `24000` | A call that asks for the fast tier but whose prompt is longer than this goes to the default tier. |
| `person_facing` | `[pitch, followup, linkedin_dm, deck_html]` | Features whose output a person will send; they always use the default tier. |
| `features` | `{}` | Pin a feature to a tier, e.g. `{scoring: fast, research: default}`. Config names tiers, never models; models are set with `LLM_MODEL_FAST` and `LLM_MODEL_DEFAULT`. |
| `guard` → `enabled` | `true` | Screen untrusted text (job posts, replies, news, web pages, engager lists, and every data block in a prompt) for prompt-injection attempts before any model sees it. |
| `guard` → `block_score` | `3` | The score at which text is held. Each known pattern adds 2 or 3 (asking to ignore instructions, asking for the system prompt, role markers, breaking out of the data block, hidden characters, exfiltration links, jailbreak phrases). |

Held text never reaches a model: the step shows as failed with the reason, and the item waits on the Spend page under **Security screen**, where a person lets that exact text through or keeps it out. The Spend page also shows how calls were routed. `make eval-guard` prints the screen's catch rate and false alarms on a labelled set.

### `web_search` (optional, M60)

Web search lanes: weekly web searches whose results the fast model turns into leads. Use them for leads the job boards miss, such as companies that just raised money or contract roles posted on company sites. Off by default; needs a SerpApi key (Settings → Connections).

| Field | Default | What it does |
|---|---|---|
| `enabled` | `false` | Turns the weekly run on (it also needs `SCHEDULER_ENABLED=true`; **Run now** in Settings works without it) |
| `day_of_week`, `hour_utc` | `sun`, `20` | When the weekly run starts, in UTC |
| `results_per_query` | `10` | Search results per query (1–20) |
| `max_leads_per_lane` | `15` | The most leads one lane can add per run |
| `location_rule` | `""` | Who a lead must be open to, in plain words; the model drops results that clearly break it |
| `lanes` | `[]` | The lanes, below |

Each lane has a `key` (snake_case), a `label` (shown in Settings), an `engagement` (`contract`: a contract role to take on; `outreach`: a company to reach out to, role or not), `queries` (one or more searches), `max_age_days` (default 10; sent to the search as past day, week, month or year) and an optional `brief` saying what a good lead is.

The model only answers with result numbers, so a lead's link always comes from the search results. Results that read like instructions to the AI are dropped before the model sees them. Each lead then goes through the same duplicate check, noise gate, scoring and pitch draft as a job-board posting (the job-title filter is skipped: the lane already chose it), and shows a **Contract** or **Outreach** badge in the pipeline.

## scoring.yaml

| Field | Meaning |
|---|---|
| `active_pack` | The `id` of the pack in use. |
| `packs` | One or more scoring packs. Only the active one runs; keep others as examples. |

Each pack:

| Field | Meaning |
|---|---|
| `id` | A unique key. |
| `name` | The full name, shown on the lead page. |
| `label` | A short name for small spaces. |
| `scale` | `min` and `max`: the score range for every dimension (for example 1–5). |
| `dimensions` | What is scored. Each has a `key`, a `label`, a `weight` and a `rubric`. Weights are normalised if they don't add up to 1, with a warning. The rubric is a Jinja2 template and may use `lead`, `job`, `company` and `dimension`. |
| `tiers` | A list of `min_total` and `label` pairs. The weighted total (0–100) picks the highest tier it reaches. |
| `gap_threshold` | A dimension scoring at or below this is shown as a gap. |
| `gap_recommendations` | Per dimension key: the one-line advice shown for a gap. |

## compliance.yaml

| Field | Meaning |
|---|---|
| `regions` | One entry per region key. Each has `law` (a name for display, such as `CASL`) and `rules`. |
| `region_membership` | Maps country codes to region keys (`DE: EU`). A country that is its own region key needs no entry. |
| `footer_template` | Jinja2 for the footer added to every email. It may use `company`, `unsubscribe_url` and `recipient`, and must contain `{{ unsubscribe_url }}` if any rule requires an unsubscribe link. |
| `allowed_providers` | Which outside services may receive contact and company data, by kind: `llm`, `enrichment` (Apollo, Hunter, `serpapi`, `web`), `observability` (Langfuse), `publishing` (`postgres` for blog publishing, `ayrshare` for social posts) and `media` (`elevenlabs` for narration). A provider not listed is never called. |
| `unknown_region_policy` | What happens when a recipient's country is unknown. The only value is `all_regions`: every region's rules apply. |

The rules of the **sender's** region and the **recipient's** region both apply at send time, on the final message (the draft plus the footer). A failed rule blocks the send and is recorded.

Each rule has an `id`, a `type` and, for some types, `params`. The `id` is yours (it appears in the audit and the UI); the `type` is one of:

| Type | Params | Passes when |
|---|---|---|
| `require_sender_identity` | none | The message contains the sender's name and postal address. |
| `require_unsubscribe_link` | none | The message contains the signed unsubscribe link. |
| `require_footer_text` | `text` | The message contains this exact text (for example "within 10 business days"). |
| `suppression` | none | The recipient's address and domain aren't on the suppression list. A suppressed address is never sent to, even without this rule. |
| `daily_send_cap` | `max_per_day` | Fewer than this many emails were sent today (UTC). |
| `forbidden_phrases` | `phrases` | The subject and body contain none of these phrases (case-insensitive). The "Re: " on a genuine follow-up in a thread we started is allowed. |
| `require_verified_email` | `allow` | The address was verified in the last 30 days with a result in `allow`: `valid`, optionally `accept_all`. `invalid` and `unknown` never pass. |

---

## eval/leads.jsonl (optional)

A small labelled set for `make eval` (M18): one JSON object per line, each a fictional posting with the tier and signal a good run should give it. Without the file the eval has nothing to run and says so; the rest of the app doesn't use it. You can also build the set by reviewing: the **Eval label** card on a lead's page records its correct tier and signal (M65), stored per workspace, and `make eval` runs those alongside this file. A dashboard label whose tier or signal the current config no longer has is skipped, not an error.

| Field | Required | What it is |
|---|---|---|
| `id` | yes | Unique within the file, used in the output and in Langfuse comments |
| `company_name` | yes | The prospect |
| `job_title` | yes | The posting's title |
| `job_description` | no | The posting's text; the scorer and the signal classifier both read it |
| `company_domain` | no | Use `*.example` domains in shared configs |
| `expected_tier` | yes | A tier label of the active scoring pack |
| `expected_signal` | yes | A signal category key (or the fallback) |

The schema checks each line's shape when the config loads, and rejects a repeated `id` or the same posting (company and job title) under two ids, which would count twice and skew accuracy. Whether the labels exist in the current config (the active pack's tiers, the signal keys) is checked by `make config-check` and again when `make eval` starts, so changing the scoring pack in the dashboard can't stop the app from loading.

`make eval MODELS=a,b VARIANTS=default,strict` scores every lead with every model and scoring-prompt variant (`default` is the pipeline's `scoring.j2`; `strict` is `scoring_strict.j2`; add `scoring_<name>.j2` for your own). It prints tier accuracy, signal accuracy, failed replies and cost per lead for each pair, and posts `tier_match` and `signal_match` scores to each call's Langfuse trace. All calls run as feature `eval` inside one `cron:eval` run under the normal spend caps; with real keys it costs real money, so start with `LIMIT=3`. Signals come from the keyword classifier, so signal accuracy is the same for every variant; a miss there means a label or a category's keywords need a look.

## demo_seed.json (optional)

Fictional data for the local demo (`python scripts/demo.py`, see [LOCAL_DEMO.md](LOCAL_DEMO.md)).
Only the demo config needs one; a real deployment leaves it out. It holds the leads to import
(at least 7), a pitch and follow-up template (`{first}`, `{company}`, `{job}`, `{pain}`,
`{sender}`), replies, blacklist entries, filtered postings, and the content calendar copy.
Copy `config.demo/demo_seed.json` to start one for your own demo.

## Checking a new config end to end

`make config-check` validates the files. To see the whole pipeline with your config and no paid calls, run the app with `FAKE_PROVIDERS=true` and import a short CSV of companies on the Lead Pipeline page: each lead shows your signal categories, your scoring pack and your case studies, and the compliance panel shows your rules.
