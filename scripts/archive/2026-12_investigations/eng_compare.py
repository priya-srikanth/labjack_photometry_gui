import json, glob
rows = []
for f in sorted(glob.glob(r"N:\MICROSCOPE\Priya\Photometry\decoding\2026*\lick_regressed\lick_regressed_decoding.json")):
    if "PS136_from53" in f: continue
    R = json.load(open(f, encoding="utf-8"))["results"]
    for stem, v in sorted(R.items()):
        d = v["decoding"]; n = v.get("n_trials", {})
        g = lambda k: d.get(k, {}).get("acc", float("nan"))
        p = lambda k: d.get(k, {}).get("p_perm", 1)
        s = lambda k: f"{g(k):.2f}{'*' if p(k) < 0.05 else ' '}"
        if "cue_engaged|near/far|raw all 4" not in d: continue
        print(f"{stem[:14]}  n {n.get('cue','?'):>3}/{n.get('cue_engaged','?'):>3}  near/far {s('cue|near/far|raw all 4')} -> {s('cue_engaged|near/far|raw all 4')}  "
              f"licks {s('cue|near/far|lick behaviour')} -> {s('cue_engaged|near/far|lick behaviour')}  six {s('cue|six|raw all 4')} -> {s('cue_engaged|six|raw all 4')}  "
              f"rdL L-R {s('cue|left/right|raw rdLight L-R')} -> {s('cue_engaged|left/right|raw rdLight L-R')}")