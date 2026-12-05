"""rainmap verify: offline proof that this install gives the expected results. No network."""
from __future__ import annotations

import hashlib
import json

from . import geo, pipeline

TOL = 1e-9


def run() -> dict:
    checks = []

    sums_path = geo.ASSETS / "CHECKSUMS.json"
    if not sums_path.exists():
        checks.append({"name": "checksums_file", "ok": False, "detail": f"{sums_path} is missing"})
    else:
        for rel, want in json.loads(sums_path.read_text()).items():
            p = geo.ASSETS / rel
            got = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
            checks.append({"name": f"sha256 {rel}", "ok": got == want, "detail": "match" if got == want else f"expected {want[:12]}, got {str(got)[:12]}"})

    gpath = geo.ASSETS / "fixtures" / "golden.json"
    if not gpath.exists():
        checks.append({"name": "golden", "ok": False, "detail": f"{gpath} is missing"})
    else:
        g = json.loads(gpath.read_text())
        grib = geo.ASSETS / "fixtures" / g["fixture"]
        grid = pipeline.build_grid(grib, geo.region_rings(g["region"], geo.load_boundaries()), None)
        st = pipeline.stats(grid)
        checks.append({"name": "golden step_range", "ok": grid["grib_meta"]["stepRange"] == g["step_range"],
                       "detail": f"found {grid['grib_meta']['stepRange']}, expected {g['step_range']}"})
        for k, want in g["stats"].items():
            ok = abs(st[k] - want) <= TOL
            checks.append({"name": f"golden {g['region']} {k}", "ok": ok, "detail": f"expected {want}, got {st[k]}"})
    return {"ok": all(c["ok"] for c in checks), "checks": checks}
