"""Saved dashboard settings from the command line (M33).

    python -m cli.settings export --out my-config   # config files with the saved settings applied
    python -m cli.settings reset company            # forget a saved section; the file applies again

Export writes all five config files, so the folder can be used as CONSULTANCY_CONFIG on a new
server, kept as a backup, or committed to a private repo.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml
from sqlalchemy.orm import Session

from consultancy import loader
from services import workspace


def export(db: Session, out: Path) -> None:
    workspace.apply_saved(db)
    config = loader.get_config()
    out.mkdir(parents=True, exist_ok=True)

    def dump_yaml(name: str, data: object) -> None:
        text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
        (out / name).write_text(text, encoding="utf-8")

    dump_yaml(loader.COMPANY_FILE, config.company.model_dump(mode="json"))
    dump_yaml(loader.SIGNALS_FILE, config.signals.model_dump(mode="json"))
    dump_yaml(loader.SCORING_FILE, config.scoring.model_dump(mode="json"))
    dump_yaml(loader.COMPLIANCE_FILE, config.compliance.model_dump(mode="json"))
    studies = [s.model_dump(mode="json") for s in config.case_studies]
    (out / loader.CASE_STUDIES_FILE).write_text(
        json.dumps(studies, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def reset_section(db: Session, section: str) -> None:
    if section not in (*workspace.SECTIONS, workspace.SETUP):
        raise SystemExit(f"Unknown section {section!r}: use one of {', '.join(workspace.SECTIONS)}")
    workspace.reset(db, section)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m cli.settings", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    export_cmd = sub.add_parser("export", help="write the config files with saved settings applied")
    export_cmd.add_argument("--out", required=True, type=Path)
    reset_cmd = sub.add_parser("reset", help="forget one saved section")
    reset_cmd.add_argument("section")
    args = parser.parse_args(argv)

    import db as app_db

    session = app_db.SessionLocal()
    try:
        if args.command == "export":
            export(session, args.out.resolve())
            print(f"Wrote the config to {args.out}")
        else:
            reset_section(session, args.section)
            print(f"Reset {args.section}; the config file's values apply again.")
    finally:
        session.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
