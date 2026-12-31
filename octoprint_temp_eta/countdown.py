"""
Countdown of a single heat-up, as shown to the user.

The estimates in :mod:`octoprint_temp_eta.calculator` are stateless: each one is made from
the samples of that moment. A sensor that reports whole degrees moves them by minutes with
a single step, or leaves nothing to calculate for a few seconds. The countdown in this
module remembers what it showed before and evens that out.
"""

from __future__ import annotations

import math

# Share of the time a heater has been heating so far that the estimates are averaged over.
# A nozzle is there after 30 s and follows at once, a chamber takes its time.
AVERAGED_SHARE = 0.2

# A missing estimate is bridged for the same share, and for at least this long.
MIN_BRIDGE_S = 10.0

# Less than this is not worth showing.
MIN_ETA_S = 1.0


class Countdown:
    """
    Remaining time of one heat-up.

    Args:
        target: Target temperature in degrees the countdown belongs to
    """

    def __init__(self, target: float) -> None:
        self.target = target
        self._started: float | None = None
        self._updated = 0.0
        self._estimated = 0.0
        self._eta: float | None = None

    def update(self, now: float, estimate: float | None) -> float | None:
        """
        Let the time since the last update pass and take a new estimate into account.

        The average is taken over the logarithms: twice and half the real time cancel
        each other out.

        Args:
            now: Current time in seconds
            estimate: Newly calculated seconds to the target, None if there is none

        Returns:
            Seconds to show, or None while there is nothing to go by
        """
        if self._started is None:
            self._started = self._updated = self._estimated = now
        if now < self._updated:  # the clock was set back
            self._started += now - self._updated
            self._estimated += now - self._updated
            self._updated = now
        elapsed = now - self._updated
        averaged_s = AVERAGED_SHARE * (now - self._started)
        self._updated = now

        if self._eta is not None:
            self._eta -= elapsed
            if self._eta < MIN_ETA_S:
                self._eta = None

        if estimate is None or estimate < MIN_ETA_S:
            if now - self._estimated > max(MIN_BRIDGE_S, averaged_s):
                self._eta = None
            return self._eta

        self._estimated = now
        if self._eta is None or averaged_s <= 0:
            self._eta = estimate
        else:
            weight = 1.0 - math.exp(-elapsed / averaged_s)
            self._eta *= (estimate / self._eta) ** weight
        return self._eta
