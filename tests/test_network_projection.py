import numpy as np
from hybrid_wind.network_projection import summaries, stages
from types import SimpleNamespace


def test_same_groups_and_distinct_effects():
    s = np.array([[5.0, 9.0], [7.0, 15.0]])
    v = np.array([[9.0, 8.0], [7.0, 4.0]])
    base = (s, s, s, s, np.stack([s, s, 0 * s], -1))
    other = (s, s + 2, v, s + 1, np.stack([v, 0 * v, v], -1))
    full, high, low, strong = summaries(base, other, np.array([[-60, 90], [0, 0]]), s < 10)
    assert full[0] == 3 and full[1] == 0 and full[2] == 6 and full[4] == 3
    assert full[5] == 5 and full[6] == 3
    assert tuple(full[-3:]) == (1, 1, 1)
    np.testing.assert_equal(strong, high)
    assert low[0] == 1 and low[7] == np.hypot(5, 9)


def test_update_damps_calm_and_respects_rim():
    z = np.zeros((2, 3))
    mesh = SimpleNamespace(mix=z, agl=np.stack([z + 10, z + 30]))
    dom = SimpleNamespace(mesh=mesh, rotation=(z, z + 1))
    u = np.array([[0.0, 1.0, 4.0], [2.0, 3.0, 4.0]])
    pair = np.stack([np.stack([u, z])] * 2)
    target, tapered, before = stages(dom, pair, u, z + 5, z + 5, (u != 1).astype(float))
    np.testing.assert_allclose(target, 5)
    assert before[0, 0] == 0 and before[0, 1] == 1
    np.testing.assert_allclose(before, u + 0.75 * (tapered - u) * u / np.hypot(u, 0.5))
