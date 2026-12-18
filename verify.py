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
    focus = defaultdict(list)
    if directory.name == "support-v10":
        for row in read(directory / "windows-focus.csv.gz"):
            assert row["active"] == "1"
            focus[frame_key(row)].append(int(row["us"]))
        print("Windows foreground checks", sum(map(len, focus.values())))
    pooled = defaultdict(list)
    groups = defaultdict(list)
    blocks = read(directory / "blocks.csv")
    for row in blocks:
        length = int(row["length"])
        assert int(row["foreground"]) > length and int(row["priority"]) == (31 if row["image"] == "shipped" else 36)
        assert float(row["graphics"]) == 31 and row["disabled"] == row["windows_rel"] == "0"
        assert row["width"] == "1512" and row["height"] == "982" and row["jobs"] == "13"
        if directory.name == "support-v10":
            times = [0, *focus.pop(frame_key(row)), 1000000 * length]
            assert all(0 <= b - a < 500000 for a, b in zip(times, times[1:]))
        frames = samples.pop(frame_key(row))
        assert 0 <= frames[0][0] < frames[-1][0] < 1000000 * length
        assert all(b > a and abs((b - a) / 1000 - ms) < .01
                   for (a, _), (b, ms) in zip(frames, frames[1:]))
        values = [ms for us, ms in frames if 700000 <= us < 1000000 * length - 700000]
        assert all(float(row[k]) == v for k, v in stats(values).items()), frame_key(row)
        pooled[group_key(row)].extend(values)
        groups[group_key(row)].append(row)
    assert not samples and not focus
    print(directory.name, len(blocks), "blocks,", sum(map(len, pooled.values())), "retained intervals")
    for row in read(directory / "summary.csv"):
        key = group_key(row)
        intervals = pooled.pop(key)
        result = stats(intervals)
        tests = groups.pop(key)
        assert len({b["trial"] for b in tests}) == 2
        for field in ("work_s", "host_pct", "game_cores", "other_cores"):
            result[field] = round(statistics.mean(float(b[field]) for b in tests), 3)
        assert all(float(row[k]) == v for k, v in result.items()), key
        if key[2] == "28" and key[1] in ("shift", "forest", "wave"):
            slowest = sorted(intervals, reverse=True)[:math.ceil(len(intervals) / 100)]
            low = 1000 / statistics.mean(slowest)
            print(("{game:7} {image:7} {fps:>7} FPS   1% low {low:5.2f} FPS   p99 {p99:>6} ms"
                   "   >50 ms {over50:>3}   >100 ms {over100:>3}").format(low=low, **row))
    assert not pooled and not groups and blocks


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so that validation runs.")
    root = Path(__file__).resolve().parent
    for path in sorted(root.glob("*/summary.csv")):
        verify(path.parent)
