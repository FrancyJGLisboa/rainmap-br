"""manifest.json: the proof of what ran. Same inputs give the same 'deterministic' block."""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from . import __version__

PACKAGES = ("numpy", "eccodes", "eccodeslib", "rasterio", "matplotlib", "requests")


def sha256(path: Path | None) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path and path.exists() else None


def environment() -> dict:
    """What ran it. Not part of the 'deterministic' block: it differs between machines."""
    vers = {}
    for p in PACKAGES:
        try:
            vers[p] = metadata.version(p)
        except metadata.PackageNotFoundError:
            vers[p] = None
    commit = None
    try:
        r = subprocess.run(["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=5)
        commit = r.stdout.strip() or None
    except Exception:
        pass
    return {"python": sys.version.split()[0], "platform": platform.platform(), "packages": vers, "git_commit": commit}


def write(path: Path, *, params: dict, source: dict, assets: dict, stats: dict, warnings: list[str],
          outputs: dict[str, Path], baseline: dict | None = None) -> dict:
    deterministic = {
        "tool": "rainmap-br", "version": __version__,
        "status": "ok_with_warnings" if warnings else "ok",
        "warnings": warnings,
        "params": params, "source": source, "assets": assets, "stats": stats,
    }
    if baseline is not None:
        deterministic["baseline"] = baseline
    doc = {
        "deterministic": deterministic,
        "outputs": {k: {"file": v.name, "sha256": sha256(v)} for k, v in outputs.items()},
        "environment": environment(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    path.write_text(json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    return doc
