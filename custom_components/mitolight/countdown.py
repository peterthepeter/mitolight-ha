"""Local countdown based on a monotonic BLE sample time."""

from datetime import timedelta
from math import ceil

MODES = ("automatic", "manual", "off")


class Countdown:
    def __init__(self):
        self.deadline = None
        self.end = None
        self.duration = 0
        self.fired = False
        self.due = False

    def sync(self, sample, received, now, utc, previous_end=None):
        duration = sample.get("duration", 0)
        remaining = sample.get("remaining", 0)
        if not sample.get("running") or not 0 < remaining <= duration:
            self.deadline = self.end = None
            self.fired = self.due = False
            return
        deadline = received + remaining
        end = utc + timedelta(seconds=deadline - now)
        # Allow small differences between the panel's second ticks and our clock.
        if (
            self.deadline is None
            or self.duration != duration
            or deadline > self.deadline + 5
        ):
            self.fired = (
                previous_end is not None and abs(end.timestamp() - previous_end) <= 5
            )
            self.due = False
        self.duration = duration
        self.deadline = deadline
        self.end = end

    def render(self, now, mode, manual):
        values = {"turn_due": False, "until_turn": None, "progress": None, "end": None}
        if self.deadline is None:
            return values
        seconds = max(0, ceil(self.deadline - now))
        elapsed = self.duration - seconds
        values.update(
            remaining=seconds,
            progress=round(100 * elapsed / self.duration, 1),
            end=self.end,
        )
        if not seconds:
            values.update(running=False, end=None)
            self.due = False
            return values
        offset = self.duration / 2 if mode == "automatic" else manual
        if mode == "off" or not 0 < offset < self.duration:
            self.due = False
            return values
        if not self.fired and elapsed >= offset:
            self.fired = True
            # A short session may first be seen just past the chosen offset.
            self.due = elapsed - offset <= 35
        values.update(
            turn_due=self.due, until_turn=0 if self.fired else ceil(offset - elapsed)
        )
        return values
