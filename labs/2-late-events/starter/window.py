class Windower:
    """Sum amounts per event-time window. See README.md for the rules."""

    def __init__(self, window, bound, idle):
        self.window = window      # window length in seconds
        self.bound = bound        # how far out of order events may be, in seconds
        self.idle = idle          # a partition with no events for this long is idle
        self.open_windows = {}    # window start -> (event count, total amount)
        self.late = []            # events that came after the watermark had reached the end of their window
        self.max_ts = 0

    def on_event(self, arrival_ts, partition, event_ts, amount):
        """Handle one event. Return the windows it completes as (start, count, total)."""
        self.max_ts = max(self.max_ts, event_ts)
        watermark = self.max_ts - self.bound
        start = event_ts - event_ts % self.window
        if start + self.window > watermark:
            count, total = self.open_windows.get(start, (0, 0))
            self.open_windows[start] = (count + 1, total + amount)
        done = sorted(w for w in self.open_windows if w + self.window <= watermark)
        return [(w, *self.open_windows.pop(w)) for w in done]
