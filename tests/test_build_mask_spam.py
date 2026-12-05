import importlib.util
from pathlib import Path

import rasterio

spec = importlib.util.spec_from_file_location("bms", Path(__file__).parents[1] / "tools" / "build_mask_spam.py")
bms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bms)


def test_spam_table_to_percent_grid(tmp_path):
    step = bms.STEP
    rows = ["x,y,ADM0_NAME,SOYB_A"]
    full = bms.cell_area_ha(-12.0)
    rows += [f"-55.0,-12.0,Brazil,{full}",                       # 100 percent of the cell
             f"{-55.0 + step},-12.0,Brazil,{full / 4}",          # 25 percent
             f"{-55.0 + 2 * step},-12.0,Brazil,0",               # none
             "10.0,50.0,Norway,999"]                             # other country: ignored
    t = tmp_path / "t.csv"
    t.write_text("\n".join(rows) + "\n")
    out = tmp_path / "soy.tif"
    info = bms.build(str(t), "SOYB_A", "Brazil", str(out), 1.0)
    with rasterio.open(out) as r:
        a = r.read(1)
        assert r.tags()["min_pct"] == "1.0"
    assert a.shape == (1, 3) and a.tolist() == [[100, 25, 0]]
    assert info["cells_with_crop"] == 2
