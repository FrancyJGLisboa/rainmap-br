"""Write src/rainmap/data/CHECKSUMS.json for the data files that git tracks. Run it after you change a data file, and say why in the commit.

Only tracked files count. A data file that exists on your disk but is not committed (for example a big local file) is left out,
so a clone of the repository can still pass 'rainmap verify'.
"""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src" / "rainmap" / "data"


def tracked_files() -> list[Path]:
    r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--cached", "src/rainmap/data"], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        return [ROOT / p for p in r.stdout.splitlines()]
    return [p for p in DATA.rglob("*") if p.is_file()]


def main() -> None:
    sums = {}
    for p in sorted(tracked_files()):
        if p.is_file() and p.name != "CHECKSUMS.json":
            sums[p.relative_to(DATA).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    (DATA / "CHECKSUMS.json").write_text(json.dumps(sums, indent=2, sort_keys=True) + "\n")
    print("wrote", DATA / "CHECKSUMS.json", len(sums), "files")


if __name__ == "__main__":
    main()
