"""Fake LLM and embeddings: deterministic output, token counts and a call log."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

EMBEDDING_DIMS = 1536

# Canned replies by feature, shaped like what each caller parses.
CANNED: dict[str, str] = {
    "content_topics": (
        '{"topics": [{"topic": "A fake proposed topic", "reason": "Fake reason.",'
        ' "source_url": "https://news.example/fake-article"}]}'
    ),
    "content_verify": '{"issues": []}',
    "content_social": "A fake social post about the blog.\nOne more line.",
    "content_narration": "A fake narration script. It has two sentences.",
    "content_blog": (
        "TITLE: A fake post about the topic\n"
        "SUMMARY: Fake summary in one sentence.\n"
        "---\n"
        "A fake opening paragraph.\n\n## A fake heading\n\nA fake point."
    ),
    "reply_classifier": json.dumps({"category": "interested", "reason": "Fake: wants to talk."}),
    "followup": "Hi,\n\nFollowing up on my last note with one more idea. Fake body.\n\nAvery",
    "noise_gate": json.dumps({"confidence": 0.9, "reason": "Fake: reads as a direct employer."}),
    "deck_research": json.dumps(
        {
            "industry": "Distribution",
            "company_profile": "A fictional company used by the fake LLM.",
            "top_pain_points": ["Pain point one", "Pain point two", "Pain point three"],
            "fit": "A fictional fit statement.",
            "urgency_signal": "A fictional urgency signal.",
        }
    ),
    "deck_use_cases": json.dumps(
        [
            {
                "title": "Fake use case",
                "their_problem": "A fictional problem.",
                "our_solution": "A fictional solution.",
                "proof_metric": "A fictional metric",
                "business_impact": "A fictional impact.",
                "source_case_study": "Fake case study",
            }
        ]
    ),
    "deck_html": "<!DOCTYPE html><html><body><h1>Fake deck</h1></body></html>",
}


@dataclass
class FakeLLM:
    calls: list[dict[str, Any]] = field(default_factory=list)
    # Tests may set a reply per feature here to simulate a misbehaving model.
    overrides: dict[str, str] = field(default_factory=dict)
    # Replies used in order, one per call, before overrides (multi-step features in tests).
    scripts: dict[str, list[str]] = field(default_factory=dict)

    def complete(
        self, *, model: str, system: str | None, prompt: str, max_tokens: int, feature: str
    ) -> tuple[str, int, int]:
        self.calls.append({"model": model, "feature": feature, "prompt": prompt, "system": system})
        if self.scripts.get(feature):
            text = self.scripts[feature].pop(0)
        elif feature in self.overrides:
            text = self.overrides[feature]
        elif feature in ("scoring", "eval"):
            text = _scoring_reply(prompt)
        elif feature == "research":
            text = _research_reply(prompt)
        elif feature == "content_plan":
            text = _plan_reply(prompt)
        elif feature == "web_leads":
            text = _web_leads_reply(prompt)
        elif feature == "signal_extract":
            text = _signal_reply(prompt)
        elif feature == "content_agent":
            text = _agent_reply(prompt)
        elif feature == "content_rewrite":
            text = _rewrite_reply(prompt)
        elif feature == "linkedin_dm":
            text = _dm_reply(prompt)
        else:
            text = CANNED.get(feature, f"Fake {feature} response.")
        input_tokens = math.ceil((len(system or "") + len(prompt)) / 4)
        output_tokens = min(max_tokens, math.ceil(len(text) / 4))
        return text, input_tokens, output_tokens


def _dm_reply(prompt: str) -> str:
    """LinkedIn message (M51): greets the first name the prompt asks for and thanks them when
    they engaged with a post."""
    match = re.search(r'Start with "Hi ([^,"]+),"', prompt)
    first = match.group(1) if match else "there"
    hook = (
        "Thanks for engaging with my post."
        if "your post" in prompt
        else "Saw your team is growing."
    )
    return f"Hi {first}, {hook} We help teams like yours with their data. Open to a quick chat?"


def _signal_reply(prompt: str) -> str:
    """Buying signals (M49): each numbered headline becomes an event; "names" or "appoints"
    means a leadership hire, "raises" funding, anything else company news. The company is the
    words before the verb."""
    events = []
    for n, title in re.findall(r"^\[(\d+)\] (.+)$", prompt, re.M):
        lowered = title.lower()
        verb = next(
            (v for v in (" names ", " appoints ", " raises ", " opens ") if v in lowered), ""
        )
        company = title[: lowered.index(verb)].strip() if verb else title.split(" ")[0]
        kind = (
            "leadership_hire"
            if verb in (" names ", " appoints ")
            else "funding"
            if verb == " raises "
            else "company_news"
        )
        events.append(
            {
                "n": int(n),
                "company": company,
                "kind": kind,
                "headline": title,
                "summary": "Fake summary.",
            }
        )
    return json.dumps({"events": events})


def _agent_reply(prompt: str) -> str:
    """The content assistant (M44): pick one tool from the words in the new message, then reply
    with what it returned. A message with no matching words gets a direct answer."""
    found = re.search(r"== The person's new message ==\n<<<DATA\n(.*?)\nDATA>>>", prompt, re.S)
    message = (found.group(1) if found else "").lower()
    open_post = re.search(r"^Post #(\d+):", prompt, re.M)
    if "STEP[1]" in prompt:
        observation = re.findall(r"<<<DATA\n(.*?)\nDATA>>>", prompt, re.S)[-1]
        return json.dumps({"thought": "That worked.", "reply": f"Done. {observation[:200]}"})
    post_id = int(open_post.group(1)) if open_post else None
    if "topic" in message and not message.startswith(("draft", "write")):
        call: dict[str, Any] = {"tool": "research_topics", "args": {}}
    elif "plan" in message or "calendar" in message:
        call = {"tool": "plan_calendar", "args": {"count": 3}}
    elif ("linkedin" in message or "social" in message) and post_id:
        call = {"tool": "draft_social", "args": {"post_id": post_id}}
    elif "script" in message and post_id:
        call = {"tool": "draft_script", "args": {"post_id": post_id}}
    elif ("shorter" in message or "rewrite" in message) and post_id:
        call = {"tool": "rewrite_post", "args": {"post_id": post_id, "instructions": message}}
    elif message.startswith(("draft", "write")):
        call = {"tool": "draft_post", "args": {}}
    else:
        return json.dumps({"thought": "I can answer this directly.", "reply": "Fake answer."})
    return json.dumps({"thought": f"Fake thought: use {call['tool']}.", **call})


def _rewrite_reply(prompt: str) -> str:
    """Keep the title, shorten the rest."""
    title = re.search(r"^TITLE: (.+)$", prompt.split("== The post now ==")[-1], re.M)
    name = title.group(1) if title else "Fake title"
    return f"TITLE: {name}\nSUMMARY: Fake revised summary.\n---\nFake revised body."


def _plan_reply(prompt: str) -> str:
    """One fake headline per planned slot ("1. <date>: topic ..." lines in the prompt)."""
    count = len(re.findall(r"^\d+\. \d{4}-\d{2}-\d{2}: topic", prompt, flags=re.M))
    slots = [{"headline": f"Fake headline {i + 1}", "angle": "A fake angle."} for i in range(count)]
    return json.dumps({"slots": slots})


def _research_reply(prompt: str) -> str:
    """Read the company's website first, then write a brief citing it."""
    website = re.search(r"^WEBSITE: (https?://\S+)", prompt, re.M)
    if "RESULT[" not in prompt and website:
        return json.dumps({"tool": "fetch_company_page", "args": {"url": website.group(1)}})
    source = website.group(1) if website else "https://unknown.example"
    return json.dumps(
        {
            "brief": {
                "summary": "Fake brief: the company runs sites around the clock.",
                "angle": "Night shifts are hard to cover.",
                "claims": [{"text": "Hiring for night shifts.", "source_url": source}],
                "case_study_id": None,
            }
        }
    )


def _scoring_reply(prompt: str) -> str:
    """Score every key the scoring prompt asks for: cycle through the scale, from its bottom."""
    wanted = re.findall(r'"(\w+)": <score (-?\d+)-(-?\d+)>', prompt)
    scores = {}
    for i, (key, low, high) in enumerate(wanted):
        low_i, high_i = int(low), int(high)
        scores[key] = low_i + i % (high_i - low_i + 1)
    return json.dumps(scores)


@dataclass
class FakeEmbeddings:
    calls: list[dict[str, Any]] = field(default_factory=list)

    def embed(self, *, model: str, texts: list[str]) -> tuple[list[list[float]], int]:
        self.calls.append({"model": model, "texts": list(texts)})
        vectors = [_vector(text) for text in texts]
        return vectors, sum(math.ceil(len(text) / 4) for text in texts)


def _vector(text: str) -> list[float]:
    """A deterministic unit-length vector derived from the text."""
    seed = hashlib.sha256(text.encode("utf-8")).digest()
    raw = [((seed[i % len(seed)] + i) % 251) / 250.0 - 0.5 for i in range(EMBEDDING_DIMS)]
    norm = math.sqrt(sum(x * x for x in raw)) or 1.0
    return [x / norm for x in raw]


# One shared instance each, so tests can inspect what the app sent.
fake_llm = FakeLLM()
fake_embeddings = FakeEmbeddings()


def _web_leads_reply(prompt: str) -> str:
    """Web search lanes (M60): every numbered result becomes a lead named after its title."""
    leads = [
        {
            "n": int(number),
            "company": f"{title.strip()} Co",
            "company_domain": "",
            "role": "AI Engineer (contract)",
            "location": "Remote, North America",
            "rate": "",
            "reason": "The result names the company and the role.",
        }
        for number, title in re.findall(r"^\[(\d+)\] (.+)$", prompt, re.M)
    ]
    return json.dumps({"leads": leads})
