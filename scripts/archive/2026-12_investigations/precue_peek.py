import json, glob
for f in sorted(glob.glob(r"N:\MICROSCOPE\Priya\Photometry\decoding\2026120[478]\lick_regressed\lick_regressed_decoding.json")):
    R = json.load(open(f, encoding="utf-8"))["results"]
    for stem, v in sorted(R.items()):
        d = v["decoding"]
        if "precue_nolick|near/far|raw all 4" not in d: continue
        s = lambda k: f"{d[k]['acc']:.2f}{'*' if d[k]['p_perm'] < 0.05 else ' '}(null {d[k]['chance_emp']:.2f})"
        print(stem[:14], "pre-cue near/far", s("precue_nolick|near/far|raw all 4"), " six", s("precue_nolick|six|raw all 4"),
              " L/R rdL", s("precue_nolick|left/right|raw rdLight L-R"), " | 0-3s near/far", s("cue3|near/far|raw all 4"), "six", s("cue3|six|raw all 4"))