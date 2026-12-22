"""Fill an empty database with the active config's demo data (M31).

    python -m cli.demo seed

The demo content lives in the config folder, in ``demo_seed.json`` (the Harborline demo ships
one in ``config.demo/``), so this module holds no niche text. The seed runs the real app
in-process with FAKE_PROVIDERS=true, so nothing leaves the machine and nothing is charged:
leads are imported and run through the real pipeline, some are approved and sent through the
real compliance gate (to the fake mailbox), follow-ups are drafted, replies are read from the
fake inbox, and the content calendar is planned and written. The fake model's placeholder
text is replaced with the file's hand-written copy so the screens read like a real deployment.

It refuses to run without FAKE_PROVIDERS=true, against a database that already has leads, or
when the config folder has no ``demo_seed.json``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

SEED_FILE = "demo_seed.json"
MIN_LEADS = 7  # four sent, two approved, one rejected, the rest drafts


def load() -> dict[str, Any]:
    from consultancy.loader import config_path

    path = config_path() / SEED_FILE
    if not path.exists():
        raise SystemExit(f"No {SEED_FILE} in {path.parent}: this config has no demo data.")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if len(data.get("leads", [])) < MIN_LEADS:
        raise SystemExit(f"{SEED_FILE} needs at least {MIN_LEADS} leads.")
    return data


def _check(response: Any, what: str) -> Any:
    if response.status_code >= 400:
        raise SystemExit(f"Demo seed failed at {what}: HTTP {response.status_code} {response.text}")
    return response.json() if response.content else None


def _csv_cell(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def seed() -> None:
    if os.environ.get("FAKE_PROVIDERS", "").lower() != "true":
        raise SystemExit("The demo seed only runs with FAKE_PROVIDERS=true (nothing real is sent).")

    from fastapi.testclient import TestClient
    from sqlalchemy import func

    import db as app_db
    import models
    from consultancy.loader import get_config
    from fakes.inbox import fake_inbox
    from fakes.llm import fake_llm
    from main import app

    data = load()
    session = app_db.SessionLocal()
    if session.query(func.count(models.Lead.id)).scalar():
        raise SystemExit("This database already has leads; the demo seed only fills an empty one.")

    sender = get_config().company.sender.name.split(" ")[0] or "The team"
    headers = {"Authorization": f"Bearer {os.environ['API_TOKEN']}"}
    now = datetime.now(timezone.utc)
    rows = data["leads"]

    def first(name: str | None) -> str:
        return (name or "").split(" ")[0]

    with TestClient(app) as client:

        def post(path: str, what: str, **kwargs: Any) -> Any:
            return _check(client.post(path, headers=headers, **kwargs), what)

        # The demo is already set up, so the dashboard opens on its data, not the wizard.
        post("/settings/setup-complete", "setup")

        # Blacklist first, so the import respects it.
        for entry in data.get("blacklist", []):
            post("/blacklist/", "blacklist", json={"name": entry["name"], "type": entry["type"]})

        # Leads: imported and run through the real pipeline (fake model, fake verifier).
        header = (
            "company_name,company_domain,contact_name,contact_email,contact_title,country,notes\n"
        )
        csv = header + "".join(
            ",".join(
                _csv_cell(v)
                for v in (
                    r["company"],
                    r["domain"],
                    r["contact"],
                    f"{first(r['contact']).lower()}@{r['domain']}",
                    r["title"],
                    r["country"],
                    r["notes"],
                )
            )
            + "\n"
            for r in rows
        )
        post("/leads/import", "import", files={"file": ("demo.csv", csv.encode())})

        leads = session.query(models.Lead).order_by(models.Lead.id).all()
        for i, (lead, row) in enumerate(zip(leads, rows, strict=True)):
            lead.job_title = row["job_title"]
            lead.signal_category = row["signal"]
            lead.source = ["adzuna", "theirstack", "jsearch", "serpapi"][i % 4]
            lead.pain_point_summary = row["notes"]
            lead.draft_pitch_text = data["pitch"].format(
                first=first(row["contact"]),
                company=row["company"],
                job=row["job_title"].lower(),
                pain=row["why"],
                sender=sender,
            )
            lead.created_at = (now - timedelta(days=len(rows) - i, hours=i)).replace(tzinfo=None)
        session.commit()

        # Four approved and sent through the real compliance gate (fake mailbox), two approved
        # and waiting, one rejected; the rest stay drafts to review.
        for lead in leads[:6]:
            post(f"/leads/{lead.id}/approve", "approve")
        for lead in leads[:4]:
            post(
                f"/outreach/leads/{lead.id}/send-pitch",
                "send",
                json={
                    "to_email": lead.contact_email,
                    "subject": data["subject"].format(company=lead.company_name),
                },
            )
        post(f"/leads/{leads[6].id}/reject", "reject", json={"reason": data["reject_reason"]})

        # Age two sends so their first follow-up is due, then draft it.
        session.expire_all()
        for lead in leads[2:4]:
            for item in session.query(models.Outreach).filter(models.Outreach.lead_id == lead.id):
                if item.sent_at:
                    item.sent_at = item.sent_at - timedelta(days=6)
        session.commit()
        fake_llm.scripts["followup"] = [
            data["followup"].format(
                first=first(lead.contact_name), company=lead.company_name, sender=sender
            )
            for lead in leads[2:4]
        ]
        post("/outreach/followups/run", "follow-ups")

        # Replies from the fake inbox to the first sent emails.
        def first_message_id(lead_id: int) -> str | None:
            row = (
                session.query(models.Outreach)
                .filter(models.Outreach.lead_id == lead_id, models.Outreach.message_id.isnot(None))
                .order_by(models.Outreach.id)
                .first()
            )
            return row.message_id if row else None

        replies = data.get("replies", [])[:4]
        for lead, reply in zip(leads, replies, strict=False):
            fake_inbox.reply(
                from_email=lead.contact_email or "",
                subject=reply["subject"].format(company=lead.company_name),
                body=reply["body"].format(sender=sender, first=first(lead.contact_name)),
                in_reply_to=first_message_id(lead.id),
            )
        fake_llm.scripts["reply_classifier"] = [
            json.dumps({"category": r["category"], "reason": r["reason"]}) for r in replies
        ]
        post("/outreach/inbox/poll", "inbox")

        # Content: a planned calendar, one written post with its social post and narration.
        plan = data.get("plan", [])
        if get_config().company.content.enabled and plan:
            fake_llm.scripts["content_plan"] = [json.dumps({"slots": plan})]
            slots = post("/content/plan", "plan", json={"count": len(plan)})
            for slot in slots[:-1]:
                post(f"/content/plan/{slot['id']}/approve", "approve slot")
            fake_llm.scripts["content_blog"] = [data["blog"]]
            check = data.get("blog_check", {"issues": []})
            fake_llm.scripts["content_verify"] = [json.dumps(check)]
            written = post(f"/content/plan/{slots[0]['id']}/write", "write")
            post(f"/content/{written['id']}/approve", "approve post")
            if data.get("social"):
                fake_llm.scripts["content_social"] = [data["social"]]
                post(f"/content/{written['id']}/social", "social")
            if data.get("narration"):
                fake_llm.scripts["content_narration"] = [data["narration"]]
                post(f"/content/{written['id']}/media", "narration")
            if data.get("topics"):
                fake_llm.scripts["content_topics"] = [json.dumps(data["topics"])]
                post("/content/topics/propose", "topics")

    # Postings the noise gate kept out, as a real search run would log them.
    filtered = data.get("filtered", [])
    for i, row in enumerate(filtered):
        session.add(
            models.NoiseGateLog(
                source=row["source"],
                company_name=row["company"],
                job_title=row["job_title"],
                reason_code=row["reason_code"],
                reason=row["reason"],
                created_at=now - timedelta(days=i // 2, hours=i),
            )
        )
    session.commit()
    total = session.query(func.count(models.Lead.id)).scalar()
    session.close()
    print(f"Demo data ready: {total} leads, {len(filtered)} filtered postings, a content calendar.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m cli.demo", description=__doc__)
    parser.add_argument("command", choices=["seed"])
    parser.parse_args(argv)
    seed()
    return 0


if __name__ == "__main__":
    sys.exit(main())
