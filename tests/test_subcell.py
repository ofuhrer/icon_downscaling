import numpy as np
import pytest

from hybrid_wind.subcell_extract import indices


def test_only_exact_coordinates_on_either_axis_order():
    coords = np.array([[25, 75], [175, 125]])
    for a in (np.arange(25, 250, 50), np.arange(225, 0, -50)):
        np.testing.assert_array_equal(a[indices(a, coords)], coords)
        for bad in [coords - 50, coords + 1, coords + 100]:
            with pytest.raises(ValueError):
                indices(a, bad)


def test_five_points_preserve_equal_mass_ranks_and_flat_cell():
    from hybrid_wind.subcell import quadrature

    a = np.stack([np.arange(25), np.arange(25)[::-1], np.ones(25)])
    ix = quadrature(a)
    np.testing.assert_equal(ix[0], [2, 7, 12, 17, 22])
    np.testing.assert_equal(ix[2], ix[0])
    np.testing.assert_equal(np.take_along_axis(a, ix, 1).mean(1), a.mean(1))
    with pytest.raises(ValueError):
        quadrature(a[:, :24])


def test_distribution_preserves_scalar_and_components_without_rotating():
    from hybrid_wind.subcell_wind import distribute

    wind = np.array([[6.0, 3.0, -4.0], [0.0, 0.0, 0.0], [2.0, 0.0, 0.0]], dtype="f4")
    target = np.arange(75, dtype=float).reshape(3, 25)
    x = distribute(wind, target)
    np.testing.assert_allclose(x.mean(1), wind, atol=1e-12)
    np.testing.assert_allclose(x[0, :, 1] * 4, -3 * x[0, :, 2])
    np.testing.assert_array_equal(x[1], 0.0)
    np.testing.assert_array_equal(
        distribute(wind, target * 0), np.repeat(wind[:, None], 25, axis=1)
    )
    for err in [target[:, 1:], -target, target + np.nan]:
        with pytest.raises(ValueError):
            distribute(wind, err)
    with pytest.raises(ValueError):
        distribute(wind - 1.5, target)


def test_geodetic_nearest_including_edge_and_ties():
    from hybrid_wind.subcell_wind import nearest

    x = np.tile(np.arange(11) * 50, (4, 1))
    p = dict(
        x=x, y=x, e=np.array([125.0, 375.0, 250.0, 175.0]), n=np.array([125.0, 375.0, 250.0, 225.0])
    )
    np.testing.assert_array_equal(nearest(p), [0, 24, 12, 11])
    with pytest.raises(ValueError):
        nearest(dict(p, e=p["e"] - 1))


def test_replay_requires_original_station_support_and_both_centres():
    from hybrid_wind.subcell_cases import check, PATCH, REV, MANIFEST, HICAR

    d = dict(ids=np.arange(48), e=np.arange(48), n=np.arange(48), ending_utc=np.arange(24))
    target = dict(
        ids=d["ids"],
        ending=d["ending_utc"],
        targets=np.zeros((24, 2, 48, 25)),
        source="test",
        patch=PATCH,
        hicar=HICAR,
        revision=REV,
        manifest=MANIFEST,
    )
    ref = np.zeros((24, 2, 48))
    check(d, d, target, "test", ref)
    with pytest.raises(ValueError):
        check(d, d, target, "changed", ref)
    with pytest.raises(AssertionError):
        check(d, dict(d, e=d["e"] + 1), target, "test", ref)
    ref[1, 1, 0] = 0.000021
    with pytest.raises(AssertionError):
        check(d, d, target, "test", ref)
