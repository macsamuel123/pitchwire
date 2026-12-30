"""``make eval``: compare models and scoring prompts on the labelled leads (M18).

Usage::

    python -m cli.eval [--models a,b] [--prompt-variant default,strict] [--limit N]

``--models`` defaults to the model the pipeline scores with; ``--prompt-variant`` defaults to
``default``. Every (model, variant) pair scores every lead in the config's
``eval/leads.jsonl``, inside one ``cron:eval`` run under the normal spend caps, and the table
shows tier accuracy, signal accuracy, failed replies and cost per lead for each pair. Scores
are posted to each call's Langfuse trace when tracing is on.

Exit codes: 0 done, 1 the eval couldn't start (config or variant problem), 2 a spend cap
stopped it, 3 the model provider can't be used (no key, a refused key, no connection), 130
stopped with Ctrl-C. When stopped, the table shows the leads that finished.
"""

from __future__ import annotations

import argparse
import logging
import sys

import db
from consultancy.loader import ConfigError, get_config
from services import budget, eval_harness, llm
from services.errors import ProviderUnavailable

RUN_NAME = "cron:eval"


def _list(value: str) -> list[str]:
    items = [part.strip() for part in value.split(",") if part.strip()]
    if not items:
        raise argparse.ArgumentTypeError("give at least one value")
    return list(dict.fromkeys(items))  # a name given twice runs once


def parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m cli.eval", description=__doc__.split("\n")[0])
    parser.add_argument("--models", type=_list, default=None, help="comma-separated model IDs")
    parser.add_argument(
        "--prompt-variant",
        dest="variants",
        type=_list,
        default=[eval_harness.DEFAULT_VARIANT],
        help="comma-separated scoring prompt variants (default: default)",
    )
    parser.add_argument("--limit", type=int, default=None, help="only the first N leads")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    args = parse(sys.argv[1:] if argv is None else argv)
    models_ = args.models or [llm.model_for("fast")]
    session = db.SessionLocal()
    try:
        # Check before opening the run, so a config mistake leaves no empty run behind.
        eval_harness.check(get_config(), args.variants, session)
    except (eval_harness.EvalError, ConfigError) as exc:
        session.close()
        print(f"Eval can't start:\n{exc}", file=sys.stderr)
        return 1
    try:
        with budget.run_scope(RUN_NAME) as run:
            print(f"Eval run {run.run_id} ({run.session_id})")
            results = eval_harness.run(models_, args.variants, args.limit, session)
    except (eval_harness.EvalError, ConfigError) as exc:
        print(f"Eval can't start:\n{exc}", file=sys.stderr)
        return 1
    except budget.BudgetExceeded as exc:
        partial = getattr(exc, "partial", [])
        print(eval_harness.report(partial))
        print(f"Stopped: the {exc.cap} cap was reached. The rows above are what finished.")
        return 2
    except ProviderUnavailable as exc:
        print(eval_harness.report(getattr(exc, "partial", [])))
        print(f"Stopped: {exc}")
        return 3
    except KeyboardInterrupt as exc:
        print(eval_harness.report(getattr(exc, "partial", [])))
        print("Stopped by Ctrl-C. The rows above are what finished; the run is marked failed.")
        return 130
    finally:
        llm.flush()
        session.close()
    print(eval_harness.report(results))
    wrong = eval_harness.misses(results)
    if wrong:
        print("Misses:\n" + wrong)
    return 0


if __name__ == "__main__":
    sys.exit(main())
