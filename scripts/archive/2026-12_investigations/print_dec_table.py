import json
import sys

t = json.load(open(sys.argv[1]))["table"]
for r in t:
    ps = " ".join(f"{k[4:]}:{v:.2f}" for k, v in sorted(r["per_session"].items()))
    print(f"{r['animal']} {r['align']:4} {r['task']:10} {r['features']:12} {r['kind']:15} mean {r['mean_full']:.2f} | {ps}")
