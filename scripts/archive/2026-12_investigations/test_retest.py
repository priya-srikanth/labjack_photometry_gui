"""Day-to-day reliability: 12/3 (20 min) vs first 20 min of 12/4, evoked dF/F per fibre."""
import numpy as np
import pandas as pd

df = pd.read_csv(r"N:\MICROSCOPE\Priya\Photometry\qc\response_vs_time_20261204\trial_responses_raw.csv")
df = df[df.minute <= 20]
pd.set_option("display.width", 220)
rows = []
for (an, fib), g in df.groupby(["animal", "fibre"]):
    a, b = g[g.date == 20261203], g[g.date == 20261204]
    for m in ("cue_dff", "rew_dff"):
        sd = np.sqrt((a[m].var() + b[m].var()) / 2)
        rows.append(dict(animal=an, fibre=fib, measure=m, n03=len(a), n04=len(b),
                         mean03=a[m].mean() * 100, mean04=b[m].mean() * 100,
                         ratio=b[m].mean() / a[m].mean(), d_day=(b[m].mean() - a[m].mean()) / sd,
                         cv_trial=sd / abs((a[m].mean() + b[m].mean()) / 2)))
r = pd.DataFrame(rows)
print(r.round(2).to_string(index=False))
r.to_csv(r"N:\MICROSCOPE\Priya\Photometry\qc\response_vs_time_20261204\test_retest_20min.csv", index=False)
# minimal detectable change (80% power, alpha .05) for a within-animal pre/post comparison of trial means
for n in (50, 100, 200, 300):
    print(f"n={n} trials per session: detectable d = {2.8 * np.sqrt(2 / n):.2f}")
