"""``make config-check``: validate a consultancy config folder.

Usage: ``python -m consultancy.check [folder]``. Without an argument it checks the folder named
by CONSULTANCY_CONFIG. Exits 0 when valid and 1 with a readable error otherwise.
"""

from __future__ import annotations

import logging
import sys

from consultancy.loader import (
    ConfigError,
    config_path,
    eval_label_problems,
    load_config,
    resolve,
)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    try:
        folder = resolve(args[0]) if args else config_path()
        config = load_config(folder)
    except ConfigError as exc:
        print(f"Config invalid:\n{exc}", file=sys.stderr)
        return 1
    problems = eval_label_problems(config)
    if problems:
        print("Config invalid:\n" + "\n".join(problems), file=sys.stderr)
        return 1
    pack = config.scoring.active()
    print(
        f"Config OK: {config.path}\n"
        f"  company:      {config.company.name} (region {config.company.region})\n"
        f"  signals:      {len(config.signals.categories)} categories, "
        f"fallback {config.signals.fallback_category}\n"
        f"  case studies: {len(config.case_studies)}\n"
        f"  scoring:      active pack {pack.id} ({len(pack.dimensions)} dimensions), "
        f"{len(config.scoring.packs)} packs\n"
        f"  compliance:   regions {', '.join(config.compliance.regions)}\n"
        f"  eval set:     {len(config.eval_leads)} labelled leads"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
