import numpy as np

from rainmap import geo


def test_regrid_is_exact_on_a_plane():
    lat = np.arange(0.0, 5.0)
    lon = np.arange(10.0, 16.0)
    data = lat[:, None] * 2 + lon[None, :]  # plane: exact under bilinear
    dl = np.array([3.5, 0.25])
    dn = np.array([12.25, 14.75])
    out = geo.regrid_bilinear(lat, lon, data, dl, dn)
    expect = dl[:, None] * 2 + dn[None, :]
    assert np.allclose(out, expect)


def test_inside_square():
    ring = np.array([[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]], dtype=float)
    m = geo.inside([ring], np.array([-1.0, 1.0, 3.0]), np.array([1.0, 5.0]))
    assert m.tolist() == [[False, True, False], [False, False, False]]


def test_boundaries_have_27_states():
    b = geo.load_boundaries()
    assert len(b) == 27 and "MT" in b
