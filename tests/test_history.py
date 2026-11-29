"""Tests for the measurement history and the age-decay equations (Batch 2)."""
import math

import pytest

from algorithms.history import (DEFAULT_PRIOR, MeasurementHistory, Observation, decay_weight,
                                estimate_from_observations, median_prior)

TAU = 1800.0  # 30 minutes in seconds


# ---------------- age decay ----------------
def test_decay_weight_known_values():
    assert decay_weight(0, TAU) == pytest.approx(1.0)
    assert decay_weight(TAU, TAU) == pytest.approx(math.exp(-1))       # one tau old -> 0.368
    assert decay_weight(300, TAU) == pytest.approx(math.exp(-300 / 1800))


def test_decay_is_monotonic_older_means_smaller_weight():
    ages = [0, 300, 1800, 7200, 21600, 86400]
    weights = [decay_weight(a, TAU) for a in ages]
    assert weights == sorted(weights, reverse=True)
    assert weights[-1] < 1e-12           # 24 h old is practically ignored


def test_decay_rejects_bad_inputs():
    with pytest.raises(ValueError):
        decay_weight(-1, TAU)
    with pytest.raises(ValueError):
        decay_weight(10, 0)


def test_minutes_to_seconds_consistency():
    """Age in seconds with tau = 30 min must equal age in minutes with tau = 30."""
    assert decay_weight(15 * 60, 30 * 60) == pytest.approx(decay_weight(15, 30))


# ---------------- confidence and estimate ----------------
def test_effective_count_and_confidence_hand_computed():
    obs = [Observation("c", -0.0, 0.8), Observation("c", -1800.0, 0.6)]   # ages 0 and 1800 at now=0
    est = estimate_from_observations("c", obs, 0.0, TAU, 1.0, 0.5)
    n_c = 1.0 + math.exp(-1)
    assert est.n_c == pytest.approx(n_c)
    assert est.confidence == pytest.approx(n_c / (n_c + 1.0))
    expected = (0.8 + math.exp(-1) * 0.6 + 1.0 * 0.5) / (n_c + 1.0)
    assert est.q_hat == pytest.approx(expected)


def test_recent_observation_contributes_more_than_old_one():
    recent = estimate_from_observations("c", [Observation("c", -60.0, 0.9)], 0.0, TAU, 1.0, 0.5)
    old = estimate_from_observations("c", [Observation("c", -86400.0, 0.9)], 0.0, TAU, 1.0, 0.5)
    assert recent.confidence > old.confidence
    assert recent.q_hat > old.q_hat > 0.5 - 1e-9     # recent pulls towards 0.9, old stays at prior


def test_old_data_estimate_moves_to_prior():
    est = estimate_from_observations("c", [Observation("c", -86400.0, 1.0)], 0.0, TAU, 1.0, 0.5)
    assert est.q_hat == pytest.approx(0.5, abs=1e-9)
    assert est.confidence == pytest.approx(0.0, abs=1e-9)


def test_confidence_increases_with_more_observations():
    def conf(n):
        obs = [Observation("c", -60.0 * (j + 1), 0.7) for j in range(n)]
        return estimate_from_observations("c", obs, 0.0, TAU, 1.0, 0.5).confidence
    assert conf(0) == 0.0 < conf(1) < conf(3) < conf(10) < 1.0


def test_no_history_is_safe():
    est = estimate_from_observations("c", [], 0.0, TAU, 1.0, 0.5)
    assert est.num_observations == 0 and est.n_c == 0.0 and est.confidence == 0.0
    assert est.q_hat == pytest.approx(0.5) and est.newest_age_s is None


def test_future_observations_are_ignored():
    est = estimate_from_observations("c", [Observation("c", 100.0, 0.9)], 0.0, TAU, 1.0, 0.5)
    assert est.num_observations == 0


def test_estimate_validates_parameters():
    with pytest.raises(ValueError):
        estimate_from_observations("c", [], 0.0, TAU, 0.0, 0.5)      # n0 must be > 0
    with pytest.raises(ValueError):
        estimate_from_observations("c", [], 0.0, TAU, 1.0, 1.5)      # prior outside [0, 1]


# ---------------- prior ----------------
def test_prior_median_and_default():
    assert median_prior([]) == DEFAULT_PRIOR == 0.5
    assert median_prior([0.2, 0.9, 0.4]) == pytest.approx(0.4)
    assert median_prior([0.2, 0.4]) == pytest.approx(0.3)


# ---------------- SQLite store ----------------
def test_store_add_and_retrieve_sorted_by_time():
    h = MeasurementHistory()
    h.add("a", -10, 0.5)
    h.add("a", -100, 0.7)
    h.add("b", -50, 0.3)
    assert [o.timestamp_s for o in h.observations("a")] == [-100, -10]
    assert h.count() == 3 and h.count("b") == 1 and h.observations("zzz") == []


def test_store_rejects_invalid_quality_and_ids():
    h = MeasurementHistory()
    for bad in (-0.1, 1.1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            h.add("a", 0, bad)
    with pytest.raises(ValueError):
        h.add("", 0, 0.5)
    with pytest.raises(ValueError):
        h.add("a", float("nan"), 0.5)


def test_store_prior_uses_all_networks_and_respects_now():
    h = MeasurementHistory()
    assert h.prior() == 0.5                       # empty -> 0.5
    h.add("a", -10, 0.2)
    h.add("b", -10, 0.8)
    h.add("c", -10, 0.5)
    assert h.prior(now_s=0) == pytest.approx(0.5)
    assert h.prior(now_s=-100) == 0.5             # nothing before t=-100 -> default


def test_store_estimate_matches_pure_function():
    h = MeasurementHistory()
    for j in range(5):
        h.add("lib", -(300 + 60 * j), 0.76)
    est = h.estimate("lib", 0.0, TAU, 1.0)
    ref = estimate_from_observations("lib", h.observations("lib"), 0.0, TAU, 1.0, 0.76)
    assert est.q_hat == pytest.approx(ref.q_hat) and est.confidence == pytest.approx(ref.confidence)


def test_persistence_between_runs(tmp_path):
    db = str(tmp_path / "history.db")
    first = MeasurementHistory(db)
    first.add("lib", -120, 0.7)
    first.add("lib", -60, 0.8)
    first.close()
    second = MeasurementHistory(db)               # a "new run" re-opens the same file
    assert [o.quality for o in second.observations("lib")] == [0.7, 0.8]
    second.close()


def test_clear_and_context_manager():
    with MeasurementHistory() as h:
        h.add("a", 0, 0.5)
        h.clear()
        assert h.count() == 0
