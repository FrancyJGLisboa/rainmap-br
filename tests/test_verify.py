from rainmap import cli, verify


def test_verify_passes_on_a_good_install(capsys):
    res = verify.run()
    assert res["ok"], [c for c in res["checks"] if not c["ok"]]
    assert cli.main(["verify"]) == 0
    assert "VERIFY OK" in capsys.readouterr().out


def test_verify_catches_a_changed_data_file(tmp_path, monkeypatch):
    import shutil
    from rainmap import geo

    shutil.copytree(geo.ASSETS, tmp_path / "data")
    (tmp_path / "data" / "boundaries" / "br_uf.geojson").write_text("{}")
    monkeypatch.setattr(geo, "ASSETS", tmp_path / "data")
    assert verify.run()["ok"] is False
