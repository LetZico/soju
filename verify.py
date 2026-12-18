"""Recompute the frame statistics from the recorded Metal HUD samples with Python 3."""
from collections import defaultdict
import csv
import gzip
import math
from pathlib import Path
import statistics


def read(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt", newline="") as f:
        return list(csv.DictReader(f))


def stats(intervals):
    values = sorted(intervals)
    n = len(values)
    seconds = math.fsum(values) / 1000
    return dict(frames=n, seconds=round(seconds, 6), fps=round(n / seconds, 3),
                p95=values[math.ceil(.95 * n) - 1], p99=values[math.ceil(.99 * n) - 1],
                worst=values[-1], over50=sum(x > 50 for x in values),
                over100=sum(x > 100 for x in values), over250=sum(x > 250 for x in values))


def frame_key(row):
    return row["trial"], row["block"]


def group_key(row):
    return row["game"], row["scene"], row["workers"], row["image"]


def verify(directory):
    samples = defaultdict(list)
    for row in read(directory / "frames.csv.gz"):
        samples[frame_key(row)].append((int(row["end_us"]), float(row["frame_ms"])))
    pooled = defaultdict(list)
    groups = defaultdict(list)
    blocks = read(directory / "blocks.csv")
    for row in blocks:
        length = int(row["length"])
        assert int(row["foreground"]) > length and int(row["priority"]) == (31 if row["image"] == "shipped" else 36)
        assert float(row["graphics"]) == 31 and row["disabled"] == row["windows_rel"] == "0"
        assert row["width"] == "1512" and row["height"] == "982" and row["jobs"] == "13"
        values = [ms for us, ms in samples.pop(frame_key(row)) if 700000 <= us < 1000000 * length - 700000]
        assert all(float(row[k]) == v for k, v in stats(values).items()), frame_key(row)
        pooled[group_key(row)].extend(values)
        groups[group_key(row)].append(row)
    assert not samples
    print(directory.name, len(blocks), "blocks,", sum(map(len, pooled.values())), "retained intervals")
    for row in read(directory / "summary.csv"):
        key = group_key(row)
        result = stats(pooled.pop(key))
        tests = groups.pop(key)
        assert len({b["trial"] for b in tests}) == 2
        for field in ("work_s", "host_pct", "game_cores", "other_cores"):
            result[field] = round(statistics.mean(float(b[field]) for b in tests), 3)
        assert all(float(row[k]) == v for k, v in result.items()), key
        if key[2] == "28" and key[1] in ("shift", "forest", "wave"):
            print("{game:7} {image:7} {fps:>7} FPS   p99 {p99:>6} ms   >50 ms {over50:>3}   >100 ms {over100:>3}".format(**row))
    assert not pooled and not groups and blocks


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so that validation runs.")
    root = Path(__file__).resolve().parent
    for path in sorted(root.glob("*/summary.csv")):
        verify(path.parent)
