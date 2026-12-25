class Windower:
    """Sum amounts per event-time window. See README.md for the rules."""

    def __init__(self, window, bound, idle):
        self.window = window
        self.bound = bound
        self.idle = idle
        self.open_windows = {}
        self.late = []
        self.high = {}            # partition -> highest event time seen
        self.seen_at = {}         # partition -> arrival time of its last event
        self.watermark = float("-inf")

    def on_event(self, arrival_ts, partition, event_ts, amount):
        start = event_ts - event_ts % self.window
        if start + self.window <= self.watermark:
            self.late.append((arrival_ts, partition, event_ts, amount))
        else:
            count, total = self.open_windows.get(start, (0, 0))
            self.open_windows[start] = (count + 1, total + amount)

        self.high[partition] = max(self.high.get(partition, event_ts), event_ts)
        self.seen_at[partition] = arrival_ts
        # The slowest active partition decides. An idle one is left out, or it would hold every window open.
        active = [ts for p, ts in self.high.items() if arrival_ts - self.seen_at[p] <= self.idle]
        # A watermark never moves back, even when an idle partition returns with old events.
        self.watermark = max(self.watermark, min(active) - self.bound)

        done = sorted(w for w in self.open_windows if w + self.window <= self.watermark)
        return [(w, *self.open_windows.pop(w)) for w in done]
