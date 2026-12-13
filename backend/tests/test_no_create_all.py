"""M1-C7: app code never creates tables; only Alembic migrations do."""

import ast
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
SKIP_DIRS = {"tests", ".venv", "venv", "__pycache__"}


def _app_sources() -> list[Path]:
    return [
        path
        for path in BACKEND_DIR.rglob("*.py")
        if not SKIP_DIRS.intersection(path.relative_to(BACKEND_DIR).parts)
    ]


def test_no_create_all_call_outside_tests_M1_C7() -> None:
    offenders = []
    for path in _app_sources():
        for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                if name == "create_all":
                    offenders.append(f"{path.relative_to(BACKEND_DIR)}:{node.lineno}")
    assert offenders == [], f"create_all called in app code: {offenders}"


def test_scan_covers_app_modules_M1_C7() -> None:
    names = {path.name for path in _app_sources()}
    assert {"main.py", "db.py", "models.py"} <= names
