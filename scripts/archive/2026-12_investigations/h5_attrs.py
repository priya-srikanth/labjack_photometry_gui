import sys
import h5py

for p in sys.argv[1:]:
    with h5py.File(p, "r") as f:
        print("==", p)
        def show(name, obj):
            for k, v in obj.attrs.items():
                s = str(v)
                if any(w in (name + k).lower() for w in ("dac", "led", "amp", "offset", "gain", "power", "note", "carrier", "freq")):
                    print(f"  {name}/{k}: {s[:200]}")
        show("", f)
        f.visititems(show)
