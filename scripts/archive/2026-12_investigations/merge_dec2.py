import json
from pathlib import Path

D = Path(r"N:\MICROSCOPE\Priya\Photometry\decoding")
main = D / "20261221/lick_regressed/lick_regressed_decoding.json"
extra = D / "20261221_PS136_from53min/lick_regressed_merged_into_20261221/lick_regressed_decoding.json"
a = json.loads(main.read_text(encoding="utf-8"))
b = json.loads(extra.read_text(encoding="utf-8"))
a["results"].update(b["results"])
a["notes"] = ["PS136_20261221_133126: trials and lick-kernel fit restricted to minute >= 53 (lick detection failed before); --from-min 53"]
main.write_text(json.dumps(a, indent=1), encoding="utf-8")
print("merged", list(a["results"]))
