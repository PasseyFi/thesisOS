#!/usr/bin/env python3
"""Launch ThesisOS FastAPI (:8000) and Vite (:5173) with Ctrl+C shutdown."""

from __future__ import annotations

import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / "frontend"
BACKEND_HEALTH = "http://127.0.0.1:8000/api/portfolio"
FRONTEND_HEALTH = "http://127.0.0.1:5173/"
STARTUP_TIMEOUT_SEC = 90


def _port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _which_pnpm() -> str:
    for name in ("pnpm", "pnpm.cmd", "pnpm.exe"):
        found = shutil.which(name)
        if found:
            return found
    raise SystemExit("pnpm was not found on PATH. Install pnpm, then run: pnpm --dir frontend install")


def _popen(command: list[str], cwd: Path) -> subprocess.Popen[bytes]:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    kwargs: dict[str, object] = {
        "cwd": str(cwd),
        "stdout": None,
        "stderr": None,
        "env": env,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(command, **kwargs)  # type: ignore[arg-type]


def _http_ready(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return 200 <= response.status < 500
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return False


def _wait_until_ready(url: str, proc: subprocess.Popen[bytes], label: str) -> None:
    deadline = time.time() + STARTUP_TIMEOUT_SEC
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit(f"{label} exited during startup with code {proc.returncode}")
        if _http_ready(url):
            return
        time.sleep(0.4)
    raise SystemExit(f"{label} did not become ready at {url} within {STARTUP_TIMEOUT_SEC}s")


def _stop(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        proc.kill()
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(line_buffering=True)

    if not FRONTEND_DIR.is_dir():
        raise SystemExit(f"Missing frontend directory: {FRONTEND_DIR}")
    if not (FRONTEND_DIR / "node_modules").is_dir():
        raise SystemExit("Frontend dependencies are missing. Run: pnpm --dir frontend install")
    if _port_in_use(8000):
        raise SystemExit("Port 8000 is already in use. Stop the other process and retry.")
    if _port_in_use(5173):
        raise SystemExit("Port 5173 is already in use. Stop the other process and retry.")

    pnpm = _which_pnpm()
    backend: subprocess.Popen[bytes] | None = None
    frontend: subprocess.Popen[bytes] | None = None

    def _handle_signal(_signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _handle_signal)

    try:
        print("Starting ThesisOS...")
        backend = _popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            ROOT,
        )
        frontend = _popen(
            [pnpm, "dev", "--host", "127.0.0.1", "--port", "5173"],
            FRONTEND_DIR,
        )
        _wait_until_ready(BACKEND_HEALTH, backend, "FastAPI")
        _wait_until_ready(FRONTEND_HEALTH, frontend, "Vite")
        print("Backend:  http://127.0.0.1:8000")
        print("Frontend: http://127.0.0.1:5173")
        print("Press Ctrl+C to stop both servers.")
        while True:
            if backend.poll() is not None:
                raise SystemExit(f"FastAPI exited with code {backend.returncode}")
            if frontend.poll() is not None:
                raise SystemExit(f"Vite exited with code {frontend.returncode}")
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nShutting down ThesisOS...")
        return 0
    finally:
        _stop(frontend)
        _stop(backend)


if __name__ == "__main__":
    raise SystemExit(main())
