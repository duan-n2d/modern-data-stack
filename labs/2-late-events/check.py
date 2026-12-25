import random
from pathlib import Path

from common import load

WINDOW, BOUND, IDLE = 60, 30, 120
SILENT, BACK = 900, 1500  # in the second stream partition 1 sends nothing between these times
STARTER_FAILS = {
    "every event is either in a window or in late",
    "window totals are correct",
    "each window is emitted as soon as the watermark reaches its end",
    "a silent partition does not stop results",
    "a partition that comes back does not move the watermark back",
}


def events(seed=3, seconds=3600, stall=False):
    """Return (arrival_ts, partition, event_ts, amount) in arrival order. Partition 1 is a slower producer."""
    rng = random.Random(seed)
    out = []
    for t in range(seconds):
        for partition, lag in ((0, 0), (1, 45)):
            sent = BACK if stall and partition == 1 and SILENT <= t < BACK else t  # the backlog arrives all at once
            if rng.random() < 0.7 and t // WINDOW != 8:  # only the offline phone has events in this minute
                out.append((sent + lag + rng.uniform(0, 25), partition, t, rng.randint(100, 5000)))
    for i in range(12):  # a phone that was offline for a long time
        t = 200 + i * 40
        out.append((t + 1500 + i, 0, t, 1000))
    return sorted(out)


def reference(stream):
    """The rules in README.md, computed directly. Returns (results, number of late events).

    A result is (arrival time at which it was emitted, window start, event count, total amount).
    """
    high, seen_at, windows, late, watermark, output = {}, {}, {}, 0, float("-inf"), []
    for arrival, partition, ts, amount in stream:
        start = ts // WINDOW * WINDOW
        if watermark >= start + WINDOW:
            late += 1
        else:
            windows.setdefault(start, []).append(amount)
        high[partition] = max(high.get(partition, ts), ts)
        seen_at[partition] = arrival
        slowest = min(high[p] for p in high if arrival - seen_at[p] <= IDLE)
        watermark = max(watermark, slowest - BOUND)
        for w in sorted(windows):
            if watermark >= w + WINDOW:
                amounts = windows.pop(w)
                output.append((arrival, w, len(amounts), sum(amounts)))
    return output, late


def run(module, stream):
    windower = module.Windower(WINDOW, BOUND, IDLE)
    emitted, max_open = [], 0
    for arrival, partition, ts, amount in stream:
        emitted += [(arrival, *result) for result in windower.on_event(arrival, partition, ts, amount)]
        max_open = max(max_open, len(windower.open_windows))
    return emitted, windower, max_open


def moments(results):
    return {(arrival, w) for arrival, w, _, _ in results}


def check(work: Path, report):
    module = load(work / "window.py")

    stream = events()
    emitted, windower, max_open = run(module, stream)
    expected, late = reference(stream)
    counted = sum(n for _, _, n, _ in emitted) + sum(n for n, _ in windower.open_windows.values())
    report.ok("every event is either in a window or in late", counted + len(windower.late) == len(stream),
              f"{len(stream)} events in, {counted} in windows, {len(windower.late)} in late")
    starts = [w for _, w, _, _ in emitted]
    report.ok("each window is emitted once", len(starts) == len(set(starts)), f"{len(starts)} results for {len(set(starts))} windows")
    totals = {result[1:] for result in expected}
    wrong = [result[1] for result in emitted if result[1:] not in totals]
    report.ok("window totals are correct", emitted and not wrong and len(emitted) == len(expected),
              f"{len(wrong)} of {len(emitted)} windows differ; {late} events are late by the rules" + (f"; first wrong window starts at {wrong[0]}" if wrong else ""))
    off = len(moments(emitted) ^ moments(expected))
    report.ok("each window is emitted as soon as the watermark reaches its end", not off, f"{off} results are too early, too late or missing")
    report.ok("state stays bounded", max_open <= 6, f"at most {max_open} windows open at once")

    stalled = events(stall=True)
    emitted, windower, _ = run(module, stalled)
    expected, late = reference(stalled)
    back = min(arrival for arrival, partition, ts, _ in stalled if partition == 1 and ts >= SILENT)
    during = [{r for r in results if SILENT + BOUND + WINDOW < r[0] < back} for results in (emitted, expected)]
    report.ok("a silent partition does not stop results", during[0] == during[1],
              f"partition 1 is silent from {SILENT} s to {back:.0f} s; {len(during[0] & during[1])} of {len(during[1])} results in that time are right")
    after = [{r for r in results if r[0] >= back} for results in (emitted, expected)]
    report.ok("a partition that comes back does not move the watermark back", after[0] == after[1] and len(windower.late) == late,
              f"{len(after[0] ^ after[1])} results differ after {back:.0f} s; {len(windower.late)} late events, by the rules {late}")
