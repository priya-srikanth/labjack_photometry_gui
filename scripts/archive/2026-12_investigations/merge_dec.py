import json
from pathlib import Path
D = Path(r"N:\MICROSCOPE\Priya\Photometry\decoding")
main, extra = D / "20261221/lick_regressed", D / "20261221_PS136_from53min/lick_regressed"
a = json.loads((main / "lick_regressed_decoding.json").read_text(encoding="utf-8"))
b = json.loads((extra / "lick_regressed_decoding.json").read_text(encoding="utf-8"))
print(list(a.keys()), list(a["results"]), list(b["results"]))
a["results"].update(b["results"])
a.setdefault("notes", []).append("PS136_20261221_133126: trials and lick-kernel fit restricted to minute >= 53 (lick detection failed before); --from-min 53")
(main / "lick_regressed_decoding.json").write_text(json.dumps(a, indent=1), encoding="utf-8")
f = (main / "findings.txt").read_text(encoding="utf-8").rstrip("\n")
g = (extra / "findings.txt").read_text(encoding="utf-8").splitlines()[1:]
g = [ln.replace("PS136:", "PS136 (from minute 53 only):", 1) for ln in g]
(main / "findings.txt").write_text(f + "\n" + "\n".join(g) + "\nLICK DETECTION: PS135 poor all session; PS136 poor until ~min 53. Lick-based results (licks alone, lick-regressed, hit trials) are unreliable for PS135 12/21.\n", encoding="utf-8")
print((main / "findings.txt").read_text(encoding="utf-8"))