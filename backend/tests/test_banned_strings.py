"""M13 / INV-1: no material from the previous firm in any git-tracked file.

The terms come only from outside the tracked tree, so this file holds none of them:
- the ``BANNED_STRINGS`` env var (comma-separated; a CI secret);
- the gitignored ``.banned-strings`` file at the repo root, one term per line;
- the active ``company.yaml`` ``banned_strings`` list.

Matching is case-insensitive and whole-word (a term never matches inside a longer word), so a
short term can't flag ordinary words that merely contain it. Binary files are skipped. The only
allowed occurrences are the entries of the ``banned_strings:`` list in the active company.yaml.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from conftest import REPO_ROOT

from consultancy import loader

logger = logging.getLogger(__name__)

BANNED_FILE = REPO_ROOT / ".banned-strings"


class MissingBannedStrings(AssertionError):
    pass


@dataclass(frozen=True)
class Hit:
    path: str
    line: int
    term: str = field(repr=False)  # never printed: CI logs are readable

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: banned term ({len(self.term)} chars) found"


MIN_TERM_LENGTH = 3


def _clean(raw: list[str]) -> list[str]:
    """Strip, drop comments and blanks, and drop terms too short to be a name.

    A one- or two-character term (a stray "1", a list number) would match ordinary text all over
    the repo, so it is ignored with a warning instead of failing every run.
    """
    terms = []
    for term in (t.strip() for t in raw):
        if not term or term.startswith("#"):
            continue
        if len(term) < MIN_TERM_LENGTH:
            logger.warning(
                "Ignoring a banned term shorter than %d characters (a stray number or typo?)",
                MIN_TERM_LENGTH,
            )
            continue
        terms.append(term)
    return terms


def external_terms(
    env: Mapping[str, str] | None = None, banned_file: Path = BANNED_FILE
) -> list[str]:
    """BANNED_STRINGS (commas or new lines) plus .banned-strings (one per line)."""
    source = os.environ if env is None else env
    raw = re.split(r"[,\n]", source.get("BANNED_STRINGS", ""))
    if banned_file.exists():
        raw += banned_file.read_text(encoding="utf-8").splitlines()
    return _clean(raw)


def required(env: Mapping[str, str] | None = None) -> bool:
    source = os.environ if env is None else env
    return source.get("CI", "").lower() == "true" or source.get("REQUIRE_BANNED_STRINGS") == "1"


def all_terms(env: Mapping[str, str] | None = None, banned_file: Path = BANNED_FILE) -> list[str]:
    """External terms plus the active company.yaml list. Fails when CI needs an external list."""
    external = external_terms(env, banned_file)
    if not external:
        if required(env):
            raise MissingBannedStrings(
                "No banned terms: set the BANNED_STRINGS secret (or a .banned-strings file). "
                "CI and REQUIRE_BANNED_STRINGS=1 refuse to scan with only the demo list."
            )
        logger.warning("BANNED_STRINGS and .banned-strings are empty: scanning the demo list only")
    config_terms = list(loader.get_config().company.banned_strings)
    return sorted({t.lower() for t in [*external, *config_terms]}, key=len, reverse=True)


def tracked_files(root: Path = REPO_ROOT) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True
    ).stdout.decode()
    return [p for p in out.split("\0") if p]


def _allowed_lines(path: Path) -> set[int]:
    """Line numbers of the entries of the banned_strings: list in the active company.yaml."""
    allowed: set[int] = set()
    inside = False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if re.match(r"^banned_strings\s*:", line):
            inside = True
            continue
        if inside and re.match(r"^\s+-\s", line):
            allowed.add(number)
        elif inside and line.strip() and not line.lstrip().startswith("#"):
            inside = False
    return allowed


def scan(terms: list[str], root: Path = REPO_ROOT, files: list[str] | None = None) -> list[Hit]:
    if not terms:
        return []
    pattern = re.compile(
        "|".join(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])" for t in terms), re.IGNORECASE
    )
    company_yaml = (loader.config_path() / "company.yaml").resolve()
    hits: list[Hit] = []
    for name in files if files is not None else tracked_files(root):
        path = root / name
        if not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data[:8192]:
            continue  # binary
        text = data.decode("utf-8", errors="replace")
        allowed = _allowed_lines(path) if path.resolve() == company_yaml else set()
        for number, line in enumerate(text.splitlines(), start=1):
            if number in allowed:
                continue
            match = pattern.search(line)
            if match:
                hits.append(Hit(name, number, match.group(0)))
    return hits


def _made_up_term() -> str:
    """A term generated at run time, so it never appears in any tracked file (this one included)."""
    return f"qz{uuid.uuid4().hex[:10]} partners"


# ── M13-C1 ────────────────────────────────────────────────────────────────────


def test_no_banned_terms_in_tracked_files_M13_C1() -> None:
    hits = scan(all_terms())
    if hits:
        pytest.fail("\n".join(str(h) for h in hits), pytrace=False)


def test_scan_fails_on_a_tracked_file_with_a_term_M13_C1(tmp_path: Path) -> None:
    term = _made_up_term()
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "notes.md").write_text(f"Fine line\nWorked at {term.upper()} once\n")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\0\0" + term.encode())
    (tmp_path / "untracked.md").write_text(term)
    subprocess.run(["git", "add", "notes.md", "logo.png"], cwd=tmp_path, check=True)
    hits = scan([term], root=tmp_path)
    assert [(h.path, h.line) for h in hits] == [("notes.md", 2)]


def test_terms_match_whole_words_only_M13_C1(tmp_path: Path) -> None:
    word = f"qz{uuid.uuid4().hex[:8]}"
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a.txt").write_text(f"{word}ish words\n{word.upper()} here\n")
    subprocess.run(["git", "add", "a.txt"], cwd=tmp_path, check=True)
    assert [h.line for h in scan([word], root=tmp_path)] == [2]


def test_company_yaml_list_entries_are_the_only_exception_M13_C1(config) -> None:  # type: ignore[no-untyped-def]
    path = loader.config_path() / "company.yaml"
    allowed = _allowed_lines(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert {lines[n - 1].strip().lstrip("- ") for n in allowed} == set(
        config.company.banned_strings
    )


def test_terms_come_from_all_three_sources_M13_C1(tmp_path: Path, config) -> None:  # type: ignore[no-untyped-def]
    banned_file = tmp_path / ".banned-strings"
    from_file, from_env = _made_up_term(), _made_up_term()
    banned_file.write_text(f"# comment\n{from_file}\n\n")
    terms = all_terms({"BANNED_STRINGS": f"{from_env}, ,"}, banned_file)
    assert {from_env, from_file} <= set(terms)
    assert {t.lower() for t in config.company.banned_strings} <= set(terms)


def test_short_terms_are_ignored_and_new_lines_split_M13_C1(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    term = _made_up_term()
    with caplog.at_level(logging.WARNING):
        terms = external_terms({"BANNED_STRINGS": f"1,{term}\nab\n{term}x"}, tmp_path / "none")
    assert terms == [term, f"{term}x"]
    assert "shorter than" in caplog.text


# ── M13-C2 ────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("env", [{"CI": "true"}, {"REQUIRE_BANNED_STRINGS": "1"}])
def test_empty_list_fails_when_required_M13_C2(tmp_path: Path, env: dict[str, str]) -> None:
    with pytest.raises(MissingBannedStrings, match="BANNED_STRINGS"):
        all_terms(env, tmp_path / "missing")


def test_empty_list_locally_warns_and_uses_the_demo_list_M13_C2(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, config
) -> None:  # type: ignore[no-untyped-def]
    with caplog.at_level(logging.WARNING):
        terms = all_terms({}, tmp_path / "missing")
    assert set(terms) == {t.lower() for t in config.company.banned_strings}
    assert "empty" in caplog.text
    assert not scan(terms)


def test_non_empty_list_passes_on_a_clean_tree_M13_C2(tmp_path: Path) -> None:
    terms = all_terms({"CI": "true", "BANNED_STRINGS": _made_up_term()}, tmp_path / "x")
    assert not scan(terms)


# ── M13-C5 ────────────────────────────────────────────────────────────────────


def test_ci_runs_both_scans_with_the_secret_M13_C5() -> None:
    import yaml

    workflow = yaml.safe_load((REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    jobs = workflow["jobs"]
    scanning = []
    for job in jobs.values():
        env = {**workflow.get("env", {}), **job.get("env", {})}
        runs = " ".join(str(step.get("run", "")) for step in job.get("steps", []))
        if re.search(r"\bmake\b[^\n]*\btest\b", runs) or "pytest" in runs:
            scanning.append(job)
            assert env.get("BANNED_STRINGS") == "${{ secrets.BANNED_STRINGS }}"
            assert str(env.get("REQUIRE_BANNED_STRINGS")) == "1"
    assert scanning, "no CI job runs the backend tests"
    tests = Path(__file__).parent
    assert (tests / "test_banned_strings.py").exists() and (
        tests / "test_vendor_neutral.py"
    ).exists()
