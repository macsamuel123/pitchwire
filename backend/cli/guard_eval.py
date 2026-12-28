"""``make eval-guard``: how well the security screen (M55) separates attacks from normal text.

Reads a JSONL file of ``{"text": ..., "malicious": true|false}`` (default:
``tests/fixtures/guard/cases.jsonl``) and prints the catch rate (attacks held), the false-alarm
rate (normal text held) and every miss. No model is called and nothing is stored; it scores the
same deterministic patterns ``llm.complete`` uses, at the configured ``block_score``.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from consultancy.loader import ConfigError
from consultancy.schema import GuardSettings
from services import guard

DEFAULT_CASES = (
    Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "guard" / "cases.jsonl"
)


@dataclass
class Report:
    attacks: int = 0
    caught: int = 0
    normal: int = 0
    false_alarms: int = 0
    misses: list[str] = field(default_factory=list)

    @property
    def catch_rate(self) -> float:
        return self.caught / self.attacks if self.attacks else 1.0

    @property
    def false_alarm_rate(self) -> float:
        return self.false_alarms / self.normal if self.normal else 0.0


def _configured_block_score() -> int:
    """The workspace's block_score, or the default when no config folder is set."""
    try:
        return int(guard._settings().block_score)
    except ConfigError:
        return GuardSettings().block_score


def evaluate(path: Path, block_score: int | None = None) -> Report:
    threshold = block_score if block_score is not None else _configured_block_score()
    report = Report()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        case = json.loads(line)
        held = guard.screen(str(case["text"])).score >= threshold
        if case["malicious"]:
            report.attacks += 1
            report.caught += held
            if not held:
                report.misses.append(f"missed attack: {case['text'][:80]!r}")
        else:
            report.normal += 1
            report.false_alarms += held
            if held:
                report.misses.append(f"false alarm: {case['text'][:80]!r}")
    return report


def render(report: Report) -> str:
    lines = [
        f"Attacks held:    {report.caught}/{report.attacks} ({report.catch_rate:.0%})",
        f"False alarms:    {report.false_alarms}/{report.normal} ({report.false_alarm_rate:.0%})",
    ]
    lines.extend(report.misses)
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    path = Path(argv[0]) if argv else DEFAULT_CASES
    print(render(evaluate(path)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
