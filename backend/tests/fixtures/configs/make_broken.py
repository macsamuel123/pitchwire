"""Regenerate the broken_* fixtures: each is acme_legal_ops with exactly one thing wrong.

Run from this folder: ``python make_broken.py``. The expected error for each one is asserted
in tests/test_config.py.
"""

from __future__ import annotations

import shutil
from pathlib import Path

HERE = Path(__file__).parent
BASE = HERE / "acme_legal_ops"


def replace(name: str, old: str, new: str):
    def edit(folder: Path) -> None:
        file = folder / name
        text = file.read_text()
        assert old in text, (name, old)
        file.write_text(text.replace(old, new, 1))

    return edit


def delete(name: str):
    return lambda folder: (folder / name).unlink()


BROKEN = {
    "broken_missing_file": delete("scoring.yaml"),
    "broken_missing_field": replace("company.yaml", "name: Acme Legal Ops\n", ""),
    "broken_wrong_type": replace(
        "signals.yaml",
        "search:\n",
        "relevance:\n  min_description_matches: lots\nsearch:\n",
    ),
    "broken_duplicate_category": replace(
        "signals.yaml",
        "{key: LEGAL_OPS_GENERAL, label: Legal operations",
        "{key: CONTRACT_BACKLOG, label: Legal operations",
    ),
    "broken_fallback_not_category": replace(
        "signals.yaml", "fallback_category: LEGAL_OPS_GENERAL", "fallback_category: NOT_A_CATEGORY"
    ),
    "broken_unknown_signal_match": replace(
        "case_studies.json",
        '"signal_match": ["CONTRACT_BACKLOG"]',
        '"signal_match": ["MISSING_SIGNAL"]',
    ),
    "broken_active_pack": replace(
        "scoring.yaml", "active_pack: legal_ops", "active_pack: no_such_pack"
    ),
    "broken_color_token": replace("signals.yaml", "color: indigo", "color: neon-green"),
    "broken_rubric_variable": replace(
        "scoring.yaml",
        'rubric: "Score {{ dimension.label }}."',
        'rubric: "Score {{ secret_env }}."',
    ),
    "broken_footer_variable": replace(
        "compliance.yaml",
        "Unsubscribe: {{ unsubscribe_url }}",
        "Unsubscribe: {{ unsubscribe_url }} {{ lead.email }}",
    ),
    "broken_daily_cap_params": replace(
        "compliance.yaml",
        "      - {id: us-suppression, type: suppression}",
        "      - {id: us-suppression, type: suppression}\n      - {id: us-cap, type: daily_send_cap, params: {}}",
    ),
    "broken_empty_phrases": replace(
        "compliance.yaml",
        "      - {id: us-suppression, type: suppression}",
        "      - {id: us-suppression, type: suppression}\n      - {id: us-phrases, type: forbidden_phrases, params: {phrases: []}}",
    ),
    "broken_duplicate_rule_id": replace(
        "compliance.yaml",
        "{id: us-unsubscribe, type: require_unsubscribe_link}",
        "{id: us-sender-identity, type: require_unsubscribe_link}",
    ),
    "broken_membership_region": replace(
        "compliance.yaml", "footer_template:", "region_membership:\n  DE: EU\nfooter_template:"
    ),
    "broken_company_region": replace("company.yaml", "region: US", "region: BR"),
}


def main() -> None:
    for name, edit in BROKEN.items():
        target = HERE / name
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(BASE, target)
        edit(target)
        print("wrote", name)


if __name__ == "__main__":
    main()
