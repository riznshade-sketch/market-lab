"""Checks that ml.py never uses future information. Uses made-up prices, so no database needed."""
import sqlite3

import numpy as np
import pandas as pd

import ml


def fake_prices():
    days = pd.bdate_range("2017-01-01", "2020-12-31")
    stocks = [f"S{i}" for i in range(10)]
    rng = np.random.default_rng(0)
    close = pd.DataFrame(100 * np.exp(rng.normal(0, 0.02, (len(days), 10)).cumsum(axis=0)), days, stocks)
    volume = pd.DataFrame(rng.uniform(1e5, 1e6, close.shape), days, stocks)
    return close, volume


def test_future_prices_do_not_change_past_predictions():
    close, volume = fake_prices()
    cut = pd.Period("2019-12", "M")
    later = close.index.to_period("M") > cut
    changed_close, changed_volume = close.copy(), volume.copy()
    rng = np.random.default_rng(1)
    changed_close[later] *= rng.uniform(0.5, 1.5, changed_close[later].shape)
    changed_volume[later] *= rng.uniform(0.5, 1.5, changed_volume[later].shape)

    make = ml.MODELS["ridge alpha=1"]
    before = ml.scores(ml.build(close, volume), make)
    after = ml.scores(ml.build(changed_close, changed_volume), make)
    past = lambda s: s[s.index.get_level_values("month") <= cut]
    assert len(past(before)) > 0
    pd.testing.assert_series_equal(past(before), past(after))


def test_locked_period_is_never_loaded(tmp_path, monkeypatch):
    conn = sqlite3.connect(tmp_path / "market.db")
    pd.DataFrame({"date": ["2023-12-29", ml.LOCK, "2025-06-02"], "ticker": "S0",
                  "adj_close": 1.0, "volume": 1.0}).to_sql("prices", conn, index=False)
    conn.close()
    monkeypatch.chdir(tmp_path)
    close, _ = ml.load()
    assert close.index.max() < pd.Timestamp(ml.LOCK)