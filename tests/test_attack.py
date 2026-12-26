"""The attacks have to find the key where it leaks and nothing where it does not."""

import numpy as np
import pytest

from aesleak import attack, record
from aesleak.aes import HW, encrypt, expand_key, round_states
from aesleak.device import KEY

OTHER_KEY = bytes.fromhex("8d2e60365f17c7df1040d7501b4a7b5a")


@pytest.fixture(scope="module")
def plain():
    return record("plain", 4096, sigma=2, seed=7)


def test_correlation_equals_the_textbook_formula(rng):
    """The streaming sums against numpy's own correlation coefficient."""
    ct, power = rng.integers(0, 256, (300, 16), np.uint8), rng.normal(size=(300, 2))
    run = attack.LastRoundAttack(attack.DISTANCE, 2)
    for part in np.array_split(np.arange(300), 7):
        run.update(ct[part], power[part])
    p, guess = 5, 0xA7
    old = attack.OLD_BYTE[ct[:, p], guess]
    predicted = HW[old ^ ct[:, attack.SHIFT_ROWS[p]]]
    assert run.correlation()[p, guess, 1] == pytest.approx(np.corrcoef(predicted, power[:, 1])[0, 1], abs=1e-6)


def test_prediction_is_the_real_distance_of_the_last_round():
    """For the right key the prediction, summed over the 16 bytes, is the number of switched state bits."""
    blocks = np.arange(160, dtype=np.uint8).reshape(10, 16)
    ct, k10 = encrypt(blocks, KEY), expand_key(KEY)[10]
    total = sum(attack.DISTANCE[attack.OLD_BYTE[ct[:, p], k10[p]], ct[:, attack.SHIFT_ROWS[p]]] for p in range(16))
    states = round_states(blocks, KEY)
    assert np.array_equal(total, HW[states[:, 10] ^ states[:, 9]].sum(-1))


def test_cpa_recovers_the_whole_key(plain):
    """1500 traces with noise, all 84 samples, no hint where the last round is."""
    run = attack.LastRoundAttack(attack.DISTANCE, plain.power.shape[1])
    run.update(plain.ciphertext[:1500], plain.power[:1500])
    guess = attack.best_key(run.correlation().max(-1), KEY)
    assert guess.key == KEY
    assert guess.found == 16


def test_dpa_needs_more_traces_than_cpa(plain):
    edge = plain.power[:, 11 * plain.steps]
    found = {}
    for method, table in (("cpa", attack.DISTANCE), ("dpa", attack.single_bit())):
        curve = attack.rank_curve(plain.ciphertext, edge, KEY, table, [1000, 4096], method)
        found[method] = (curve[:, 0] == 0).sum(-1).tolist()
    assert found["cpa"][0] == 16
    assert found["dpa"][0] < 16
    assert found["dpa"][1] >= 14


def test_a_wrong_key_byte_is_reported(plain):
    guess = attack.KeyGuess(expand_key(KEY)[10].tobytes(), np.zeros(16))
    assert guess.key == KEY
    assert attack.ranks(np.eye(16, 256), KEY).min() > 0
    assert attack.remaining_bits(np.full(16, 127.5)) == pytest.approx(112.1, abs=0.1)


def test_glitches_betray_the_masked_core_without_registers():
    """Profile on one key, attack another one. The flip-flops of the same encryptions say nothing."""
    profile, target = record("naive", 8192, seed=11, key=OTHER_KEY), record("naive", 4096, seed=12)
    table = attack.InputProfile(profile.power.shape[1]).update(profile.ciphertext, profile.power, OTHER_KEY)
    sample = int(table.correlation().argmax())
    run = attack.LastRoundAttack(attack.by_value(table.table()[:, sample]))
    run.update(target.ciphertext, target.power[:, sample])
    assert attack.best_key(run.correlation()[:, :, 0], KEY).found >= 14

    edge = target.power[:, 11 * target.steps]
    run = attack.LastRoundAttack(attack.DISTANCE).update(target.ciphertext, edge)
    assert attack.best_key(run.correlation()[:, :, 0], KEY).found <= 2


def test_traces_for_needs_a_stable_success():
    assert attack.traces_for([0.1, 0.95, 0.5, 0.9, 1.0], [10, 20, 30, 40, 50]) == 40
    assert attack.traces_for([0.1, 0.2], [10, 20]) is None
