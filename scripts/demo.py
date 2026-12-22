"""Run Pitchwire locally with fictional demo data, in one command (M31).

    python scripts/demo.py

It starts the real backend and frontend against a fresh SQLite database filled with the
Harborline Analytics demo. FAKE_PROVIDERS is on: no API keys are needed, nothing is sent and
nothing is charged. Works on Windows, macOS and Linux. Stop it with Ctrl+C.

Before the first run, install the dependencies once:

    pip install -r backend/requirements.txt
    npm ci --prefix frontend

Options: --backend-port 8000, --frontend-port 3000, --keep (reuse the last demo database
instead of starting fresh).
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import NoReturn

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
DEMO_DB = BACKEND / "demo.db"
DEMO_AUTH_DB = BACKEND / "demo-auth.db"
# A fictional demo account, created on each fresh start so the login page can be tried at once.
DEMO_LOGIN = {
    "name": "Maya Okafor",
    "email": "maya@harborline.example",
    "password": "harborline-demo",
}


def fail(message: str) -> NoReturn:
    print(f"\n{message}\n", file=sys.stderr)
    sys.exit(1)


def preflight() -> str:
    """Check Python packages, Node and the frontend install; return the npm executable."""
    try:
        import fastapi  # noqa: F401
        import uvicorn  # noqa: F401
    except ImportError:
        fail(
            "The backend's Python packages aren't installed. Run:\n"
            "    pip install -r backend/requirements.txt"
        )
    npm = shutil.which("npm")
    if npm is None:
        fail(
            "Node.js (with npm) isn't installed. Get Node 22 or newer from https://nodejs.org"
        )
    if not (FRONTEND / "node_modules").exists():
        fail("The frontend isn't installed. Run:\n    npm ci --prefix frontend")
    return npm


def demo_env(backend_port: int) -> dict[str, str]:
    env = os.environ.copy()
    for name in (
        "DATABASE_URL",
        "NEXT_PUBLIC_USE_MOCKS",
        "SCHEDULER_ENABLED",
        "SEARCH_ON_STARTUP",
    ):
        env.pop(name, None)
    env.update(
        CONSULTANCY_CONFIG="config.demo",
        FAKE_PROVIDERS="true",
        ENVIRONMENT="dev",
        DATABASE_URL=f"sqlite:///{DEMO_DB.as_posix()}",
        API_TOKEN=secrets.token_hex(24),
        UNSUBSCRIBE_SECRET=secrets.token_hex(24),
        PUBLIC_BASE_URL=f"http://localhost:{backend_port}",
        HUNTER_API_KEY="fake",
        PYTHONUNBUFFERED="1",
    )
    return env


def frontend_env(
    env: dict[str, str], backend_port: int, frontend_port: int
) -> dict[str, str]:
    return env | {
        "BACKEND_URL": f"http://localhost:{backend_port}",
        "BETTER_AUTH_SECRET": secrets.token_urlsafe(32),
        "BETTER_AUTH_URL": f"http://localhost:{frontend_port}",
        "AUTH_DATABASE_URL": f"file:{DEMO_AUTH_DB.as_posix()}",
    }


def create_demo_login(frontend_port: int) -> bool:
    """Create the demo owner account. On a fresh auth database this is the first account,
    so the app allows it; afterwards sign-up is closed."""
    import json

    base = f"http://localhost:{frontend_port}"
    request = urllib.request.Request(
        f"{base}/api/auth/sign-up/email",
        data=json.dumps(DEMO_LOGIN).encode(),
        headers={"Content-Type": "application/json", "Origin": base},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60):
            return True
    except (urllib.error.URLError, OSError):
        return False


def run(args: list[str], env: dict[str, str], what: str) -> None:
    result = subprocess.run(args, cwd=BACKEND, env=env, capture_output=True, text=True)
    if result.returncode != 0:
        fail(f"{what} failed:\n{result.stdout}\n{result.stderr}")


def start(args: list[str], cwd: Path, env: dict[str, str]) -> subprocess.Popen[bytes]:
    if os.name == "nt":
        return subprocess.Popen(
            args,
            cwd=cwd,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
    return subprocess.Popen(args, cwd=cwd, env=env, start_new_session=True)


def stop(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":  # npm starts node in a child process; stop the whole tree
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)],
            capture_output=True,
            check=False,
        )
    else:
        os.killpg(process.pid, signal.SIGTERM)  # type: ignore[attr-defined,unused-ignore]
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def wait_for(url: str, seconds: int) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return True
        except (urllib.error.URLError, OSError):
            time.sleep(1)
    return False


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Pitchwire locally with demo data."
    )
    parser.add_argument("--backend-port", type=int, default=8000)
    parser.add_argument("--frontend-port", type=int, default=3000)
    parser.add_argument(
        "--keep", action="store_true", help="reuse the last demo database"
    )
    options = parser.parse_args()

    npm = preflight()
    env = demo_env(options.backend_port)
    fresh = not (options.keep and DEMO_DB.exists())
    if fresh:
        for path in (DEMO_DB, DEMO_AUTH_DB):
            if path.exists():
                path.unlink()

    print("Setting up the demo database…")
    run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "alembic/alembic.ini",
            "upgrade",
            "head",
        ],
        env,
        "Migrations",
    )
    if fresh:
        print("Filling it with fictional Harborline Analytics data…")
        run([sys.executable, "-m", "cli.demo", "seed"], env, "The demo seed")

    backend = start(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "main:app",
            "--port",
            str(options.backend_port),
        ],
        BACKEND,
        env,
    )
    frontend = start(
        [npm, "run", "dev", "--", "-p", str(options.frontend_port)],
        FRONTEND,
        frontend_env(env, options.backend_port, options.frontend_port),
    )
    try:
        if not wait_for(f"http://localhost:{options.backend_port}/health", 60):
            fail(
                f"The backend didn't start on port {options.backend_port}. If something else "
                "uses that port, try --backend-port 8010."
            )
        wait_for(f"http://localhost:{options.frontend_port}/login", 180)
        if fresh and not create_demo_login(options.frontend_port):
            print(
                "Couldn't create the demo login; the login page will ask you to create one."
            )
        print(
            "\nPitchwire demo is running:\n"
            f"    http://localhost:{options.frontend_port}\n\n"
            f"Sign in with {DEMO_LOGIN['email']} / {DEMO_LOGIN['password']}\n"
            "Everything is fictional and FAKE_PROVIDERS is on: nothing is sent or charged.\n"
            "Press Ctrl+C to stop.\n"
        )
        while backend.poll() is None and frontend.poll() is None:
            time.sleep(1)
        if backend.poll() is not None:
            print("The backend stopped.", file=sys.stderr)
        if frontend.poll() is not None:
            print("The frontend stopped.", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nStopping…")
    finally:
        stop(frontend)
        stop(backend)


if __name__ == "__main__":
    main()
