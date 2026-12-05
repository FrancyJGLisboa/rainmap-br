"""Build src/rainmap/data/boundaries/br_uf.geojson from the IBGE API. Run once. Not needed at run time."""
import json
import sys
import urllib.request
from pathlib import Path

UFS = {
    "11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO",
    "21": "MA", "22": "PI", "23": "CE", "24": "RN", "25": "PB", "26": "PE", "27": "AL",
    "28": "SE", "29": "BA", "31": "MG", "32": "ES", "33": "RJ", "35": "SP", "41": "PR",
    "42": "SC", "43": "RS", "50": "MS", "51": "MT", "52": "GO", "53": "DF",
}
URL = ("https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR"
       "?formato=application/vnd.geo+json&qualidade=intermediaria&intrarregiao=UF")


def main(out: str) -> None:
    with urllib.request.urlopen(URL, timeout=60) as r:
        gj = json.load(r)
    feats = []
    for f in gj["features"]:
        code = str(f["properties"]["codarea"])
        feats.append({"type": "Feature", "properties": {"uf": UFS[code], "ibge": code}, "geometry": f["geometry"]})
    feats.sort(key=lambda f: f["properties"]["uf"])
    assert len(feats) == 27, f"expected 27 states, got {len(feats)}"
    Path(out).write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))
    print("wrote", out, len(feats), "features")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "src/rainmap/data/boundaries/br_uf.geojson")
