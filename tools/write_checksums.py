"""Write src/rainmap/data/CHECKSUMS.json. Run it after you change any data file, and say why in the commit."""
import hashlib
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "src" / "rainmap" / "data"


def main() -> None:
    sums = {}
    for p in sorted(DATA.rglob("*")):
        if p.is_file() and p.name != "CHECKSUMS.json":
            sums[p.relative_to(DATA).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    (DATA / "CHECKSUMS.json").write_text(json.dumps(sums, indent=2, sort_keys=True) + "\n")
    print("wrote", DATA / "CHECKSUMS.json", len(sums), "files")


if __name__ == "__main__":
    main()
