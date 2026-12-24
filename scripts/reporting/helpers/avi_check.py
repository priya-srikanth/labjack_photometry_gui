"""AVI integrity without OpenCV: walk top-level RIFF chunks (must tile the file exactly),
read avih/dmlh total frames, and count frames in the CSV."""
import glob, os, struct, sys

d = sys.argv[1]
for f in sorted(glob.glob(os.path.join(d, "*.avi"))):
    size = os.path.getsize(f)
    with open(f, "rb") as fh:
        pos, riffs, total_dml, avih = 0, [], None, None
        while pos + 12 <= size:
            fh.seek(pos)
            tag, n, form = struct.unpack("<4sI4s", fh.read(12))
            if tag != b"RIFF":
                break
            riffs.append((form.decode(errors="replace"), n))
            if form == b"AVI ":
                head = fh.read(min(n, 1 << 16))
                i = head.find(b"avih")
                if i >= 0:
                    avih = struct.unpack("<I", head[i + 8 + 16:i + 8 + 20])[0]  # dwTotalFrames
                i = head.find(b"dmlh")
                if i >= 0:
                    total_dml = struct.unpack("<I", head[i + 8:i + 12])[0]
            pos += 8 + n + (n & 1)
    csv = f[:-4] + ".csv"
    rows = sum(1 for _ in open(csv, "rb")) - 1 if os.path.exists(csv) else None
    print(f"{os.path.basename(f)}  size {size:,}  RIFF chunks {len(riffs)}  ends exactly: {pos == size} "
          f"(walked {pos:,})  frames dmlh {total_dml}  avih(first RIFF) {avih}  csv rows {rows}")
