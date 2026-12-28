"""Experiment 2: the same six clues, read separately in up and down markets. 2024 onwards stays locked."""
import numpy as np
import pandas as pd

import ml  # experiment 1: same data, models, costs and years

close, volume = ml.load()
data = ml.build(close, volume)

# market state at each month-end: did the average stock rise over the past 6 months?
end = close.groupby(close.index.to_period("M")).last()
up = end.pct_change(6, fill_method=None).mean(axis=1) > 0

clues = [c for c in data.columns if c not in ("forward", "target")]
is_up = up.reindex(data.index.get_level_values("month")).to_numpy()
new = data[["forward", "target"]].copy()
for c in clues:
    new[c + "_up"] = (data[c] - 0.5) * is_up
    new[c + "_down"] = (data[c] - 0.5) * ~is_up

tested = new.index.get_level_values("month") >= pd.Period(ml.TEST_FROM, "M")
rng = np.random.default_rng(0)
luck = [ml.evaluate(new, pd.Series(rng.random(tested.sum()), index=new[tested].index)).mean()
        for _ in range(300)]
months = new[tested].index.get_level_values("month").unique()
print(f"Tested months: {len(months)}, of which market 'up': {int(up.reindex(months).sum())}\n")
for name, make in ml.MODELS.items():
    r = ml.evaluate(new, ml.scores(new, make))
    half = len(r) // 2
    a, b, beat = r[:half].mean(), r[half:].mean(), np.mean(r.mean() > np.array(luck))
    verdict = "PASS" if beat >= 0.95 and a > 0 and b > 0 else "fail"
    print(f"  {name:28s} {r.mean():+.2%}   halves {a:+.2%} / {b:+.2%}   beats {beat:.0%} of random   {verdict}")