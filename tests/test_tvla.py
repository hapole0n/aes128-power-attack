"""The leakage test: its statistics, and its verdict on the three cores."""

import numpy as np
import pytest

from aesleak import tvla
from aesleak.device import MODELS, Device


def test_welch_against_the_definition(rng):
    a, b = rng.normal(3, 2, 700), rng.normal(3.3, 1, 400)
    test = tvla.LeakageTest(1)
    order = rng.permutation(1100)
    x, fixed = np.concatenate([a, b])[order, None], (np.arange(1100) < 700)[order]
    for part in np.array_split(np.arange(1100), 9):
        test.update(x[part], fixed[part])
    first = (a.mean() - b.mean()) / np.sqrt(a.var() / 700 + b.var() / 400)
    qa, qb = (a - a.mean()) ** 2, (b - b.mean()) ** 2
    second = (qa.mean() - qb.mean()) / np.sqrt(qa.var() / 700 + qb.var() / 400)
    assert test.t()[0] == pytest.approx(first)
    assert test.t(2)[0] == pytest.approx(second)


def test_constant_samples():
    one, two = np.ones(2), np.array([1.0, 2.0])
    assert tvla.welch(one, 0 * one, 10, two, 0 * one, 10).tolist() == [0, -np.inf]


def test_the_unprotected_core_leaks_in_every_model():
    result = tvla.run(Device("plain", seed=1), 4096)
    assert all(result.leaks(model) for model in MODELS)


def test_without_registers_only_the_glitches_leak():
    result = tvla.run(Device("naive", seed=2), 8192)
    assert not result.leaks("registers")
    assert not result.leaks("settled")
    assert result.max_t("glitch") > 20


@pytest.fixture(scope="module")
def dom():
    return tvla.run(Device("dom", seed=3), 16384)


def test_the_dom_core_stays_below_the_limit(dom):
    assert {m: round(dom.max_t(m), 2) for m in MODELS if dom.leaks(m)} == {}


def test_the_masked_key_schedule_stays_below_the_limit():
    result = tvla.run(Device("dom", seed=5), 8192, target="key")
    assert {m: round(result.max_t(m), 2) for m in MODELS if result.leaks(m)} == {}


def test_the_dom_core_is_first_order_only(dom):
    """Two shares hide the mean, not the variance. This is a limit of the design, not a fault."""
    assert dom.leaks("glitch", order=2)
