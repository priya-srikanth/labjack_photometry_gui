from pathlib import Path

f = Path(r"N:\MICROSCOPE\Priya\Photometry\decoding\20261221\lick_regressed\findings.txt")
t = f.read_text(encoding="utf-8").rstrip("\n")
t = t.replace("\nPS136:", "\nPS136 (from minute 53 only):", 1)
t += ("\nLICK DETECTION: PS135 poor all session; PS136 poor until ~min 53. Licks are only missed, never false: "
      "hit trials are genuine, but licks-alone is an underestimate and lick regression removes too little.\n")
f.write_text(t, encoding="utf-8")
print(t)
