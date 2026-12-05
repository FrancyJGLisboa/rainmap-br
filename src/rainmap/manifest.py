"""manifest.json: the proof of what ran. Same inputs give the same 'deterministic' block."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from . import __version__


def sha256(path: Path | None) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path and path.exists() else None


def write(path: Path, *, params: dict, source: dict, assets: dict, stats: dict, outputs: dict[str, Path]) -> dict:
    deterministic = {
        "tool": "rainmap-br", "version": __version__, "status": "ok",
        "params": params, "source": source, "assets": assets, "stats": stats,
    }
    doc = {
        "deterministic": deterministic,
        "outputs": {k: {"file": v.name, "sha256": sha256(v)} for k, v in outputs.items()},
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    path.write_text(json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    return doc
