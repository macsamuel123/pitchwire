"""Pitch deck generation — Claude (primary) and MS Graph PowerPoint (secondary).

Three-pass approach:
  Pass 1 — Research:   Haiku identifies the company's industry, typical pain points,
                       and the right Microsoft solutions before writing a single slide.
  Pass 2 — Use Cases:  Haiku generates 3 concrete use cases anchored to real Curate
                       Analytics case studies, specific to this company's reality.
  Pass 3 — Design:     Sonnet generates a polished self-contained HTML deck with the
                       use cases as the commercial spine (problem → solution → proof).
"""

import json
import os
from pathlib import Path
from typing import List, Optional, Tuple

import anthropic

STATIC_DIR = Path(__file__).parent.parent / "static" / "decks"

CURATE_PROFILE = """
Curate Analytics is a Microsoft-specialised data and analytics boutique based in Canada.
We help mid-market companies turn fragmented, siloed data into real-time business intelligence
using the Microsoft modern data stack.

What we do:
- Microsoft Fabric implementations (Medallion Architecture, OneLake, Lakehouse)
- Power BI rollouts — from self-serve dashboards to enterprise governance
- Azure data engineering — Synapse, Data Factory, Azure SQL, Stream Analytics
- IoT & real-time analytics — Azure IoT Hub, Event Grid, Power BI streaming
- Digital workflow automation — Power Apps, Power Automate, SharePoint

Our track record:
- 60% reduction in unplanned equipment downtime (Manufacturing — Predictive Maintenance)
- Report latency from 4 days → real-time (Manufacturing — Microsoft Fabric migration)
- 80% reduction in certification reporting time (Construction — Green Building platform)
- 40% faster time-to-fill (HR — Recruitment Analytics Dashboard)
- Forecast accuracy improved from 60% → 90% (5-system data unification)

Website: curateanalytics.ca
""".strip()


def _research_company(
    client: anthropic.Anthropic,
    company_name: str,
    job_title: str,
    pain_point: str,
    tech_stack: List[str],
) -> dict:
    """
    Pass 1 — Ask Claude to research the company's industry and identify
    the most relevant pain points before generating the deck.
    Returns a dict with industry, pain_points, solutions, insight.
    """
    stack_text = ", ".join(tech_stack) if tech_stack else "unknown"

    research_prompt = f"""You are researching a prospect company before a sales pitch. Based on the signals below, identify their industry context and the most pressing data/analytics pain points companies like them typically face.

Company: {company_name}
Role they are hiring for: {job_title}
Detected pain point from job posting: {pain_point}
Known tech stack: {stack_text}

Return a JSON object (no markdown, no explanation) with exactly these keys:
{{
  "industry": "e.g. Financial Services / Manufacturing / Construction / Retail / Healthcare / Logistics",
  "company_profile": "2-sentence description of what this type of company does and why data matters to them",
  "top_pain_points": [
    "specific pain point 1 common in this industry",
    "specific pain point 2 common in this industry",
    "specific pain point 3 derived from their job posting context"
  ],
  "microsoft_fit": "1-2 sentences on which Microsoft data tools most directly solve their pain",
  "urgency_signal": "1 sentence on why this company likely needs help now, based on the role they are hiring"
}}"""

    msg = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        messages=[{"role": "user", "content": research_prompt}],
    )

    raw = msg.content[0].text.strip()  # type: ignore[union-attr]  # replaced by llm.py in M2
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Fallback if Claude wraps in markdown
        start = raw.find("{")
        end = raw.rfind("}") + 1
        return json.loads(raw[start:end]) if start >= 0 else {}


def _generate_use_cases(
    client: anthropic.Anthropic,
    company_name: str,
    industry: str,
    pain_points: list,
    capabilities: List[dict],
) -> list:
    """
    Pass 2 — Generate 3 concrete use cases specific to this company, each anchored
    to a real Curate Analytics capability. Returns a list of use case dicts.
    """
    cap_text = "\n".join(f"- {c['asset_name']}: {c['description']}" for c in capabilities[:3]) or (
        "- Microsoft Fabric Lakehouse: Unified analytics across all data sources\n"
        "- Power BI Governance: Self-serve reporting with enterprise guardrails"
    )

    pain_text = "\n".join(f"- {p}" for p in pain_points[:3])

    prompt = f"""You are building a sales pitch for Curate Analytics targeting {company_name}, a company in the {industry} sector.

Their top pain points:
{pain_text}

Curate Analytics case studies we can reference:
{cap_text}

Generate exactly 3 use cases. Each use case must:
1. Be SPECIFIC to {company_name}'s reality (not generic)
2. Map directly to ONE of the case studies above
3. Use only real metrics stated in the case study — do NOT invent numbers
4. Follow this exact format

Return a JSON array with exactly 3 objects, each with these keys:
[
  {{
    "title": "Short action-oriented title (e.g. 'Real-time production dashboards')",
    "their_problem": "1 sentence — the specific problem this company faces TODAY based on their industry",
    "our_solution": "1-2 sentences — the Microsoft tool/approach Curate would use",
    "proof_metric": "The real metric from the matched case study (e.g. '60% reduction in unplanned downtime')",
    "business_impact": "1 sentence — what changes for {company_name} after this is built",
    "source_case_study": "Name of the case study this is anchored to"
  }}
]

Return ONLY the JSON array, no explanation."""

    msg = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = msg.content[0].text.strip()  # type: ignore[union-attr]  # replaced by llm.py in M2
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("[")
        end = raw.rfind("]") + 1
        return json.loads(raw[start:end]) if start >= 0 else []


def generate_claude_deck(
    company_name: str,
    pain_point: str,
    job_title: str = "",
    tech_stack: List[str] = [],
    capabilities: List[dict] = [],
    contact_name: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Generate a self-contained HTML pitch deck using Claude (three-pass).
    Returns (relative_url, error_message). Synchronous.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        return None, "ANTHROPIC_API_KEY not configured"

    client = anthropic.Anthropic(api_key=api_key)

    # ── Pass 1: Research ──────────────────────────────────────────────────────
    research = _research_company(client, company_name, job_title, pain_point, tech_stack)

    industry = research.get("industry", "their industry")
    company_profile = research.get("company_profile", "")
    pain_points = research.get("top_pain_points", [pain_point])
    microsoft_fit = research.get("microsoft_fit", "")
    urgency_signal = research.get("urgency_signal", "")

    pain_bullets = "\n".join(f"    - {p}" for p in pain_points)
    greeting = f"Hi {contact_name}," if contact_name else ""
    stack_text = ", ".join(tech_stack) if tech_stack else "Microsoft stack"

    # ── Pass 2: Use Cases ─────────────────────────────────────────────────────
    use_cases = _generate_use_cases(client, company_name, industry, pain_points, capabilities)

    use_case_blocks = ""
    for i, uc in enumerate(use_cases[:3], 1):
        use_case_blocks += (
            f"\nUse Case {i}: {uc.get('title', '')}\n"
            f"  Problem:  {uc.get('their_problem', '')}\n"
            f"  Solution: {uc.get('our_solution', '')}\n"
            f"  Proof:    {uc.get('proof_metric', '')}\n"
            f"  Impact:   {uc.get('business_impact', '')}\n"
        )

    best_case = use_cases[0] if use_cases else {}

    # ── Pass 3: Design ────────────────────────────────────────────────────────
    deck_prompt = f"""Create a complete, self-contained HTML pitch deck for a sales outreach from Curate Analytics to {company_name}.

== RESEARCH FINDINGS (use these — do not invent new facts) ==
Industry: {industry}
About this type of company: {company_profile}
Their top pain points:
{pain_bullets}
Why Microsoft tools fit: {microsoft_fit}
Why they need help now: {urgency_signal}
Their known tech stack: {stack_text}

== OUR COMPANY (Curate Analytics) ==
{CURATE_PROFILE}

== USE CASES FOR {company_name.upper()} (the commercial spine of this deck) ==
{use_case_blocks}

== REQUIRED HTML STRUCTURE — follow this scaffold exactly ==
You MUST use this exact structure so scroll-snap and navigation work correctly.
Replace the [SLIDE N CONTENT] placeholders with the actual slide content.

<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{company_name} — Curate Analytics Proposal</title>
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  html, body {{ height: 100%; overflow: hidden; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #0a1628; color: #ffffff; }}
  #deck {{ height: 100vh; overflow-y: scroll; scroll-snap-type: y mandatory; scroll-behavior: smooth; }}
  .slide {{ height: 100vh; scroll-snap-align: start; display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 80px 60px 60px; position: relative; overflow: hidden; }}
  #nav {{ position: fixed; top: 0; left: 0; right: 0; z-index: 100; display: flex; align-items: center; justify-content: space-between; padding: 16px 32px; background: rgba(10,22,40,0.85); backdrop-filter: blur(12px); border-bottom: 1px solid rgba(255,255,255,0.08); }}
  #nav .logo {{ font-size: 13px; font-weight: 600; color: rgba(255,255,255,0.7); letter-spacing: 0.02em; }}
  #nav .dots {{ display: flex; gap: 8px; align-items: center; }}
  .dot {{ width: 8px; height: 8px; border-radius: 50%; background: rgba(255,255,255,0.25); cursor: pointer; border: none; transition: background 0.25s, transform 0.25s; }}
  .dot.active {{ background: #0071e3; transform: scale(1.3); }}
  .dot:hover {{ background: rgba(255,255,255,0.6); }}
  footer {{ position: absolute; bottom: 20px; left: 0; right: 0; text-align: center; font-size: 11px; color: rgba(255,255,255,0.3); letter-spacing: 0.05em; }}
  /* typography helpers */
  .eyebrow {{ font-size: 11px; font-weight: 600; letter-spacing: 0.12em; text-transform: uppercase; color: #0071e3; margin-bottom: 12px; }}
  .headline {{ font-size: clamp(28px, 4vw, 52px); font-weight: 700; line-height: 1.1; letter-spacing: -0.02em; margin-bottom: 16px; }}
  .subhead {{ font-size: clamp(15px, 1.8vw, 20px); color: rgba(255,255,255,0.65); line-height: 1.6; max-width: 680px; }}
  .accent {{ color: #f5a623; }}
  .blue {{ color: #0071e3; }}
  /* metric highlight */
  .metric {{ font-size: clamp(36px, 5vw, 72px); font-weight: 800; color: #f5a623; line-height: 1; }}
  /* cards row */
  .cards {{ display: flex; gap: 20px; width: 100%; max-width: 1100px; flex-wrap: wrap; justify-content: center; }}
  .card {{ background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); border-radius: 16px; padding: 28px; flex: 1; min-width: 260px; max-width: 340px; }}
  .card-title {{ font-size: 15px; font-weight: 700; margin-bottom: 10px; }}
  .card-body {{ font-size: 13px; color: rgba(255,255,255,0.65); line-height: 1.6; margin-bottom: 10px; }}
  .card-metric {{ font-size: 22px; font-weight: 800; color: #f5a623; margin-top: 12px; }}
  /* list */
  ul.deck-list {{ list-style: none; padding: 0; max-width: 700px; width: 100%; }}
  ul.deck-list li {{ padding: 12px 0; border-bottom: 1px solid rgba(255,255,255,0.08); font-size: 16px; color: rgba(255,255,255,0.85); display: flex; align-items: flex-start; gap: 12px; }}
  ul.deck-list li::before {{ content: "→"; color: #0071e3; flex-shrink: 0; margin-top: 1px; }}
  /* CTA */
  .cta-box {{ background: #0071e3; border-radius: 20px; padding: 48px 64px; text-align: center; max-width: 560px; }}
  .cta-box .cta-title {{ font-size: clamp(22px, 3vw, 36px); font-weight: 700; margin-bottom: 12px; }}
  .cta-box .cta-email {{ font-size: 18px; color: rgba(255,255,255,0.85); margin-top: 16px; }}
  @media (max-width: 640px) {{
    .slide {{ padding: 72px 24px 48px; }}
    .cards {{ flex-direction: column; }}
    .card {{ max-width: 100%; }}
    #nav {{ padding: 12px 20px; }}
  }}
</style>
</head>
<body>
<nav id="nav">
  <span class="logo">Curate Analytics</span>
  <div class="dots">
    <button class="dot active" onclick="goTo(0)" title="Cover"></button>
    <button class="dot" onclick="goTo(1)" title="About Us"></button>
    <button class="dot" onclick="goTo(2)" title="Your World"></button>
    <button class="dot" onclick="goTo(3)" title="Use Cases"></button>
    <button class="dot" onclick="goTo(4)" title="Proof"></button>
    <button class="dot" onclick="goTo(5)" title="What We Build"></button>
    <button class="dot" onclick="goTo(6)" title="Next Step"></button>
  </div>
</nav>

<div id="deck">

  <section class="slide" id="slide-0" style="background: linear-gradient(135deg, #0a1628 0%, #0d2040 100%);">
    [SLIDE 1 CONTENT — COVER]
    <footer>Curate Analytics · curateanalytics.ca</footer>
  </section>

  <section class="slide" id="slide-1" style="background: #0a1628;">
    [SLIDE 2 CONTENT — ABOUT CURATE ANALYTICS]
    <footer>Curate Analytics · curateanalytics.ca</footer>
  </section>

  <section class="slide" id="slide-2" style="background: #0d1a2e;">
    [SLIDE 3 CONTENT — WE UNDERSTAND YOUR WORLD]
    <footer>Curate Analytics · curateanalytics.ca</footer>
  </section>

  <section class="slide" id="slide-3" style="background: #0a1628;">
    [SLIDE 4 CONTENT — USE CASES]
    <footer>Curate Analytics · curateanalytics.ca</footer>
  </section>

  <section class="slide" id="slide-4" style="background: #0d1a2e;">
    [SLIDE 5 CONTENT — PROOF]
    <footer>Curate Analytics · curateanalytics.ca</footer>
  </section>

  <section class="slide" id="slide-5" style="background: #0a1628;">
    [SLIDE 6 CONTENT — WHAT WE BUILD]
    <footer>Curate Analytics · curateanalytics.ca</footer>
  </section>

  <section class="slide" id="slide-6" style="background: linear-gradient(135deg, #001a40 0%, #0a1628 100%);">
    [SLIDE 7 CONTENT — NEXT STEP]
    <footer>Curate Analytics · curateanalytics.ca</footer>
  </section>

</div>

<script>
  function goTo(i) {{
    document.getElementById('slide-' + i).scrollIntoView({{ behavior: 'smooth', block: 'start' }});
  }}
  const dots = document.querySelectorAll('.dot');
  const slides = document.querySelectorAll('.slide');
  const observer = new IntersectionObserver((entries) => {{
    entries.forEach(entry => {{
      if (entry.isIntersecting && entry.intersectionRatio >= 0.5) {{
        const idx = Array.from(slides).indexOf(entry.target);
        dots.forEach((d, i) => d.classList.toggle('active', i === idx));
      }}
    }});
  }}, {{ threshold: 0.5, root: document.getElementById('deck') }});
  slides.forEach(s => observer.observe(s));
</script>
</body>
</html>

== INSTRUCTIONS ==
Replace every [SLIDE N CONTENT — ...] placeholder with the actual slide content using the CSS classes above.
DO NOT change the scaffold structure — keep #deck, .slide, #nav, the goTo() function, and the IntersectionObserver exactly as shown.
Use .headline, .subhead, .eyebrow, .metric, .cards, .card, .deck-list, .cta-box classes for content.

Slide 1 — COVER: Headline "{greeting}A data partnership proposal for {company_name}", sub "Prepared by Curate Analytics", dark gradient, large centered type
Slide 2 — ABOUT CURATE ANALYTICS: Who we are, Microsoft data stack specialisation, 3-4 real track record metrics as a .deck-list
Slide 3 — WE UNDERSTAND YOUR WORLD: {industry} sector context, urgency signal, 3 pain point bullets
Slide 4 — USE CASES: .cards row with 3 cards — use the use cases above, each with .card-title, .card-body (their problem + our solution), .card-metric (the proof metric)
Slide 5 — PROOF ({best_case.get('source_case_study', 'Our Track Record')}): Large .metric for the headline number, context paragraph, "We did this for a similar company."
Slide 6 — WHAT WE BUILD FOR {company_name.upper()}: 3-4 .deck-list items derived from the use cases, tied to their tech stack ({stack_text})
Slide 7 — NEXT STEP: .cta-box with "Book a 20-min discovery call" and outreach@curateanalytics.ca

Return ONLY the complete HTML document starting with <!DOCTYPE html>. No explanation, no markdown fences."""

    msg = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=16000,
        messages=[{"role": "user", "content": deck_prompt}],
    )

    html = msg.content[0].text.strip()  # type: ignore[union-attr]  # replaced by llm.py in M2
    if html.startswith("```html"):
        html = html[7:]
    if html.endswith("```"):
        html = html[:-3]
    html = html.strip()

    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(c if c.isalnum() else "_" for c in company_name.lower())
    filename = f"{safe_name}_{os.urandom(4).hex()}.html"
    (STATIC_DIR / filename).write_text(html, encoding="utf-8")

    return f"/static/decks/{filename}", None


async def generate_graph_deck(
    company_name: str,
    pain_point: str,
    access_token: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Create a PowerPoint in OneDrive via Microsoft Graph. Requires OAuth2 token."""
    import httpx

    GRAPH_BASE = "https://graph.microsoft.com/v1.0"

    if not access_token:
        return None, None, "MS Graph access token not provided"

    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{GRAPH_BASE}/me/drive/root/children",
            headers=headers,
            json={
                "name": f"{company_name} - Curate Analytics Pitch.pptx",
                "file": {},
                "@microsoft.graph.conflictBehavior": "rename",
            },
        )
        resp.raise_for_status()
        item_id = resp.json()["id"]

        link_resp = await client.post(
            f"{GRAPH_BASE}/me/drive/items/{item_id}/createLink",
            headers=headers,
            json={"type": "view", "scope": "anonymous"},
        )
        link_resp.raise_for_status()
        share_url = link_resp.json().get("link", {}).get("webUrl")

    return share_url, item_id, None
