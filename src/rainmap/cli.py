"""Command line. One command does the whole job.

Exit codes: 0 ok, 1 unexpected error, 2 bad parameter, 3 data not available, 4 data file missing, 5 verify failed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import climatology, geo, manifest, normals, params as P, pipeline, render, verify
from . import sources
from .sources import gfs_aws

MASKS = {"soy": geo.ASSETS / "masks" / "soy.tif"}
CREDITS = {"soy": "Máscara de soja: IFPRI, SPAM 2020 (doi:10.7910/DVN/SWPENT)"}


def _source_warnings(source: dict, attempts: list[dict]):
    for a in attempts:
        yield f"source_fallback: {a['source']} failed ({a['error']}); used {source['id']}"


def _run(args: argparse.Namespace) -> int:
    p = P.validate(args.region, args.crop, args.days, args.cycle, args.map, args.scale, args.normal)
    lead = p.lead_hours

    mask_path = None
    if p.crop != "all":
        mask_path = MASKS[p.crop]
        if not mask_path.exists():
            raise geo.AssetMissing(f"{mask_path} is missing. Fix: build it with tools/build_mask_spam.py (see README), or use --crop all.")

    cycle, grib, source, attempts = sources.fetch(p.cycle, lead, Path(args.cache), args.source, P.parse_cycle)
    warnings = list(_source_warnings(source, attempts))

    boundaries = geo.load_boundaries()
    rings = geo.region_rings(p.region, boundaries)
    baseline = None
    if p.kind == "anomaly":
        if p.normal == "obs":
            baseline = normals.build(cycle, lead, geo.bbox(rings))
        else:
            baseline = climatology.build(cycle, lead, geo.bbox(rings), Path(args.cache))
    grid = pipeline.build_grid(grib, rings, mask_path, baseline=baseline, scale=p.scale, days=p.days)
    if baseline and baseline["meta"]["kind"] == "gfs" and (baseline["meta"]["n_absent"] or baseline["meta"]["n_corrupt"]):
        bm = baseline["meta"]
        warnings.append(f"baseline_skipped: {bm['n_absent']} absent and {bm['n_corrupt']} corrupt cycles were left out of the normal "
                        f"(absent: {', '.join(bm['absent_dates'][:5]) or 'none'}; corrupt: {', '.join(bm['corrupt_dates'][:5]) or 'none'}). "
                        f"{bm['n_samples']} cycles were used")

    # The file must hold the accumulation we asked for. A different step range would give a wrong number.
    want_step = f"0-{lead}"
    if grid["grib_meta"]["stepRange"] != want_step:
        raise gfs_aws.DataUnavailable(f"GRIB step range is '{grid['grib_meta']['stepRange']}', expected '{want_step}'")

    st = pipeline.stats(grid)
    if st.get("cells_with_data", 0) == 0:
        raise gfs_aws.DataUnavailable("no cell has data after clipping to the region and the mask")

    stem = f"{p.region}_{p.crop}_{p.days}d_{cycle:%Y%m%d%H}"
    if p.kind == "anomaly":
        stem = f"anomaly-{p.scale}{'-obs' if p.normal == 'obs' else ''}_{stem}"
    out = Path(args.out) / stem
    out.mkdir(parents=True, exist_ok=True)
    png, tif, man = out / f"{stem}.png", out / f"{stem}.tif", out / "manifest.json"
    render.write_geotiff(tif, grid)
    all_rings = [r for rr in boundaries.values() for r in rr]
    render.write_png(png, grid, p.region, p.crop, p.days, cycle, all_rings, rings, CREDITS.get(p.crop),
                     baseline["meta"] if baseline else None)

    resolved = {"region": p.region, "crop": p.crop, "days": p.days, "cycle": f"{cycle:%Y-%m-%dT%H}", "lead_hours": lead,
                "mask_min_pct": grid["min_mask_pct"], "map": p.kind, "scale": p.scale if p.kind == "anomaly" else None,
                "normal": p.normal if p.kind == "anomaly" else None}
    assets = {"boundaries_sha256": manifest.sha256(geo.BOUNDARIES), "mask_sha256": manifest.sha256(mask_path)}
    warnings += grid["warnings"]
    manifest.write(man, params=resolved, source={**source, "failed_attempts": attempts}, assets=assets, stats=st,
                   warnings=warnings, outputs={"png": png, "geotiff": tif},
                   baseline=baseline["meta"] if baseline else None)
    for w in warnings:
        print(f"WARNING {w}", file=sys.stderr)
    print(json.dumps({"status": "ok_with_warnings" if warnings else "ok", "manifest": str(man), "png": str(png),
                      "source": source["id"], "warnings": warnings, "stats": st}, ensure_ascii=False))
    print(f"OK {man}")
    return 0


def _check(_: argparse.Namespace) -> int:
    rows = {"boundaries": geo.BOUNDARIES.exists(), **{f"mask_{k}": v.exists() for k, v in MASKS.items()}}
    print(json.dumps(rows, indent=2))
    return 0 if rows["boundaries"] else 4


def _verify(_: argparse.Namespace) -> int:
    res = verify.run()
    print(json.dumps(res, indent=2))
    print("VERIFY OK" if res["ok"] else "VERIFY FAILED")
    return 0 if res["ok"] else 5


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rainmap", description="Rainfall forecast maps for Brazil. Run 'rainmap schema' for allowed values.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="make one map")
    r.add_argument("--region", required=True)
    r.add_argument("--crop", default="all")
    r.add_argument("--days", required=True)
    r.add_argument("--cycle", default="latest", help="YYYY-MM-DDTHH (UTC) or latest")
    r.add_argument("--out", default="outputs")
    r.add_argument("--map", default="forecast", choices=P.MAPS, help="forecast (mm) or anomaly (against the normal)")
    r.add_argument("--scale", default="percent", choices=P.SCALES, help="anomaly unit: percent or mm")
    r.add_argument("--normal", default="gfs", choices=P.NORMALS, help="anomaly normal: gfs (past forecasts) or obs (observed rain, MERGE)")
    r.add_argument("--cache", default=".cache")
    r.add_argument("--source", default="auto", choices=sources.CHOICES, help="auto tries aws, then nomads")
    sub.add_parser("schema", help="print every allowed value as JSON")
    sub.add_parser("check", help="list which data files exist")
    sub.add_parser("verify", help="offline proof: data file hashes and golden numbers")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "schema":
            print(json.dumps(P.schema(), indent=2))
            return 0
        if args.cmd == "check":
            return _check(args)
        if args.cmd == "verify":
            return _verify(args)
        return _run(args)
    except P.ParamError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2
    except (gfs_aws.DataUnavailable, pipeline.GridError, climatology.BaselineError) as exc:
        print(f"ERROR data: {exc}. Fix: try an earlier --cycle or --cycle latest.", file=sys.stderr)
        return 3
    except geo.AssetMissing as exc:
        print(f"ERROR asset: {exc}", file=sys.stderr)
        return 4
    except Exception as exc:  # last resort: still a clear message and a defined exit code
        print(f"ERROR unexpected: {type(exc).__name__}: {exc}. This is a bug. Please report it with the command you ran.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
