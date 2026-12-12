import os
from typing import List, Optional

import anthropic

_client: Optional[anthropic.Anthropic] = None

SYSTEM_PROMPT = """You are a pitch writer for a Microsoft-focused data analytics boutique.
Write concise, high-value cold outreach emails. Keep them under 150 words.
Lead with the prospect's pain, match it to a specific capability, end with one clear CTA.
No fluff. No generic lines. Sound like a peer, not a vendor."""


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    return _client


def generate_pitch(
    company_name: str,
    job_title: str,
    pain_point_summary: str,
    matched_capabilities: List[str],
    cta_type: str = "dashboard_demo",
    contact_name: Optional[str] = None,
) -> str:
    """Generate a personalised cold email pitch using Claude."""
    caps_text = (
        "\n".join(f"- {c}" for c in matched_capabilities)
        if matched_capabilities
        else "- No specific assets identified yet"
    )
    cta = (
        "offer a live demo of a relevant dashboard we built for a similar situation"
        if cta_type == "dashboard_demo"
        else "offer a 15-minute strategy call to explore how we can help"
    )
    greeting = f"Hi {contact_name}," if contact_name else "Hi,"

    user_prompt = f"""Write a cold outreach email for the following:

Company: {company_name}
Role they're hiring for: {job_title}
Their pain point: {pain_point_summary}
Our relevant capabilities:
{caps_text}
CTA: {cta}
Greeting: {greeting}

Output ONLY the email body. No subject line. No metadata."""

    message = _get_client().messages.create(
        model="claude-sonnet-4-6",
        max_tokens=400,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )
    return message.content[0].text.strip()  # type: ignore[union-attr]  # replaced by llm.py in M2
