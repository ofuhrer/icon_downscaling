import numpy as np
import pytest
from hybrid_wind.network_scale import kernel, fit, factors


def test_loo():
    rng = np.random.default_rng(51)
    x = rng.normal(size=(20, 5))
    y = rng.normal(size=(20, 2))
    lengths = np.array([2, 2, 3, np.inf, np.inf])
    coef, loo = fit(x, y, lengths, 0.05)
    for i in range(len(x)):
        use = np.arange(len(x)) != i
        c = np.linalg.solve(kernel(x[use], x[use], lengths) + np.eye(use.sum()) * 0.05, y[use])
        np.testing.assert_allclose(
            loo[i : i + 1], kernel(x[i : i + 1], x[use], lengths) @ c, atol=1e-12
        )
    model = dict(coords=x, coef=coef, lengths=lengths, lower=-0.1, upper=0.1)
    np.testing.assert_allclose(factors(x, model), np.exp(np.clip(y - 0.05 * coef, -0.1, 0.1)))
    np.testing.assert_array_equal(factors(x + 1e6, model), np.ones_like(y))
    with pytest.raises(ValueError):
        factors(x * np.nan, model)
