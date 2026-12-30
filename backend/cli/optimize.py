"""``make optimize``: auto-tune the scoring prompt against the labelled leads.

A strong model rewrites ``prompts/scoring.j2`` (keeping its Jinja tags), the eval harness
scores each rewrite on ``eval/leads.jsonl``, and the best one is written out for you to review.
Nothing is changed in place: if a candidate wins, paste it into ``scoring.j2`` yourself.

Usage::

    python -m cli.optimize [--count N] [--models a,b] [--limit N] [--out PATH]

Spends real money unless ``FAKE_PROVIDERS=true``. Exit codes: 0 done, 1 can't start (no
labelled leads, no usable candidates), 2 a spend cap stopped it, 3 the model can't be used,
130 Ctrl-C.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from consultancy.loader import ConfigError
from services import budget, eval_harness, llm, optimizer
from services.errors import ProviderUnavailable

RUN_NAME = "cron:optimize"
DEFAULT_OUT = "optimized_scoring.j2"


def _list(value: str) -> list[str]:
    items = [part.strip() for part in value.split(",") if part.strip()]
    if not items:
        raise argparse.ArgumentTypeError("give at least one value")
    return list(dict.fromkeys(items))


def parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m cli.optimize", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--count", type=int, default=3, help="candidate prompts to try")
    parser.add_argument("--models", type=_list, default=None, help="comma-separated model IDs")
    parser.add_argument("--limit", type=int, default=None, help="only the first N leads")
    parser.add_argument(
        "--out", default=DEFAULT_OUT, help=f"where to write the winner ({DEFAULT_OUT})"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse(sys.argv[1:] if argv is None else argv)
    try:
        with budget.run_scope(RUN_NAME) as run:
            print(f"Optimize run {run.run_id} ({run.session_id})")
            result = optimizer.optimize(count=args.count, models_=args.models, limit=args.limit)
    except (optimizer.OptimizeError, eval_harness.EvalError, ConfigError) as exc:
        print(f"Optimize can't run:\n{exc}", file=sys.stderr)
        return 1
    except budget.BudgetExceeded as exc:
        print(eval_harness.report(getattr(exc, "partial", [])))
        print(f"Stopped: the {exc.cap} cap was reached. The rows above are what finished.")
        return 2
    except ProviderUnavailable as exc:
        print(eval_harness.report(getattr(exc, "partial", [])))
        print(f"Stopped: {exc}")
        return 3
    except KeyboardInterrupt:
        print("Stopped by Ctrl-C; the run is marked failed.")
        return 130
    finally:
        llm.flush()

    print(eval_harness.report(result.results))
    if result.best_source:
        Path(args.out).write_text(result.best_source, encoding="utf-8")
        print(
            f"\nBest: {result.best_variant}. Written to {args.out} — review it, then replace "
            "prompts/scoring.j2 with it if you're happy."
        )
    else:
        print("\nBest: the current prompt. No candidate beat it, so nothing to change.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
