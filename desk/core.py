"""Shared boundaries for a local, single-user review."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / ".sources"
CONTRACTS = ROOT / "contracts"
LIMIT = 1_500_000
PYTHON = [sys.executable, "-I", "-S", "-B"]


class Refused(ValueError):
    """A verification or input boundary was not satisfied."""


def require(ok, message):
    if not ok:
        raise Refused(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def pretty(data):
    return (json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True,
                       allow_nan=False) + "\n").encode("utf-8")


def same(left, right, message):
    # True is not 1. Nor are "0", null and 0 interchangeable.
    require(canonical(left) == canonical(right), message)


def decode(raw):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            require(key not in out, "Duplicate JSON key")
            out[key] = value
        return out

    def bad_number(value):
        raise Refused("Expected whole numbers. Use a string for decimal amounts.")

    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                         parse_float=bad_number, parse_constant=bad_number)
        canonical(obj)  # disallow unpaired surrogates
        return obj
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise Refused("Unreadable UTF-8 JSON") from exc


def read(path, limit=LIMIT):
    require(path.is_file() and not path.is_symlink(), f"Missing or linked file: {path.name}")
    require(path.stat().st_size <= limit, f"Oversized file: {path.name}")
    return path.read_bytes()


def clean_env():
    keep = ("PATH", "SYSTEMROOT", "WINDIR", "TMPDIR", "TEMP", "TMP", "LANG", "LC_ALL")
    env = {name: os.environ[name] for name in keep if name in os.environ}
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1", "TZ": "UTC"})
    return env


def process(cmd, cwd=ROOT, data=b"", timeout=25, env=None, check=True):
    try:
        result = subprocess.run(cmd, input=data, capture_output=True, cwd=cwd,
                                timeout=timeout, env=clean_env() if env is None else env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused(f"Could not start or finish {Path(cmd[0]).name}: {exc}") from exc
    if check and result.returncode:
        message = result.stderr.decode("utf-8", "replace").strip()[-1300:]
        raise Refused(f"{Path(cmd[0]).name} exited {result.returncode}. {message}")
    return result


def node():
    path = shutil.which("node")
    require(path, "Install Node.js 24 and make node available on PATH.")
    return path


def runtime():
    build_id()
    require(sys.version_info[:2] == (3, 12), "Use Python 3.12 for the published trading path.")
    require(not sys.flags.optimize, "Run Python without optimization so test checks are active.")
    version = process([node(), "--version"]).stdout.decode().strip()
    require(re.fullmatch(r"v24\.\d+\.\d+", version), "Use Node.js 24 for Outcome OS A.")
    return {"python": platform.python_version(), "node": version}


def runtime_files():
    """Exact runtime layout. Tests and generated work are not executable inputs."""
    files = [ROOT / "review.py"]
    for folder in ("desk", "web", "bridges", "contracts"):
        files += [p for p in (ROOT / folder).rglob("*") if p.is_file()
                  and "__pycache__" not in p.parts and p.name != ".DS_Store"]
    return {p.relative_to(ROOT).as_posix(): sha(read(p)) for p in files}


def build_id():
    """Fail closed on a missing, new, or altered runner, contract or browser asset."""
    files = runtime_files()
    expected = read(ROOT / "RUNTIME.sha256")
    require(expected == inventory_bytes(files), "Runtime files changed. Use an intact checkout or ZIP.")
    return sha(canonical(files))


def inventory_bytes(files):
    return "".join(f"{digest}  {name}\n" for name, digest in sorted(files.items())).encode()
