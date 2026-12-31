"""Unit tests for the countdown shown to the user."""

from collections import deque
from unittest import TestCase

from octoprint_temp_eta import calculator
from octoprint_temp_eta.countdown import Countdown


def _run(estimates, start=1000.0, step=1.0):
    """Feed one estimate per *step* seconds, return what the countdown shows."""
    countdown = Countdown(60.0)
    return [
        countdown.update(start + i * step, estimate)
        for i, estimate in enumerate(estimates)
    ]


class TestCountdown(TestCase):
    """The countdown between the raw estimates and the display."""

    def test_the_first_estimate_is_shown_as_it_is(self):
        """There is nothing to average it with yet."""
        self.assertEqual(_run([None, None, 90.0]), [None, None, 90.0])

    def test_matching_estimates_count_down_steadily(self):
        """Estimates that all mean the same arrival pass through unchanged."""
        estimates = [300.0 - second for second in range(290)]
        for shown, estimate in zip(_run(estimates), estimates):
            self.assertAlmostEqual(shown, estimate, places=6)

    def test_swinging_estimates_hardly_move_it(self):
        """Estimates at half and at twice the real time cancel each other out."""
        arrival = 600.0
        estimates = [(arrival - s) * (2.0 if s % 20 < 10 else 0.5) for s in range(500)]
        shown = _run(estimates)
        for second in range(200, 500):
            with self.subTest(second=second):
                remaining = arrival - second
                self.assertAlmostEqual(shown[second], remaining, delta=0.25 * remaining)

    def test_it_follows_a_lasting_change(self):
        """A heater that turns out to be slower is believed soon."""
        shown = _run([100.0] * 100 + [400.0] * 100)
        self.assertGreater(shown[150], 250.0)
        self.assertGreater(shown[199], 330.0)

    def test_a_short_gap_is_bridged(self):
        """The countdown runs on when an estimate is missing for a moment."""
        shown = _run([90.0] + [None] * 10)
        self.assertEqual(shown, [90.0 - second for second in range(11)])

    def test_it_ends_when_estimates_stay_away(self):
        """A heater that stands still must not count down to zero."""
        shown = _run([90.0] + [None] * 30)
        self.assertIsNone(shown[11])
        self.assertIsNone(shown[-1])

    def test_a_long_heat_up_bridges_longer_gaps(self):
        """A chamber may take a minute for the next degree."""
        shown = _run([500.0 - s for s in range(300)] + [None] * 100)
        self.assertNotIn(None, shown[:350])
        self.assertIsNone(shown[-1])

    def test_a_countdown_that_ran_out_starts_over(self):
        """Less than a second left with no arrival in sight says nothing."""
        self.assertEqual(_run([3.0, None, None, None, 20.0])[2:], [1.0, None, 20.0])

    def test_a_clock_set_back_does_no_harm(self):
        """The countdown waits for one update and goes on as before."""
        countdown = Countdown(60.0)
        countdown.update(1000.0, 100.0)
        countdown.update(1050.0, 50.0)
        self.assertEqual(countdown.update(400.0, None), 50.0)
        self.assertEqual(countdown.update(405.0, None), 45.0)
        self.assertIsNone(countdown.update(413.0, None))


class TestRecordedChamber(TestCase):
    """A chamber heated from 40 to 55 C, captured on a real printer.

    The sensor reports whole degrees and swings between two of them for up to a minute.
    The ETA went from 24 min to 15 min within a few seconds, later from 4 to 7.5 min and
    back, and was missing several times.
    """

    TARGET = 55.0
    ARRIVAL_S = 701.0
    # (seconds since the target was set, new reading)
    CHANGES = (
        (0, 40.0),
        (42, 41.0),
        (64, 42.0),
        (65, 41.0),
        (67, 42.0),
        (68, 41.0),
        (73, 42.0),
        (102, 43.0),
        (107, 42.0),
        (115, 41.0),
        (117, 42.0),
        (135, 43.0),
        (136, 42.0),
        (137, 43.0),
        (153, 44.0),
        (154, 43.0),
        (155, 44.0),
        (179, 45.0),
        (216, 46.0),
        (241, 47.0),
        (242, 46.0),
        (244, 47.0),
        (292, 48.0),
        (331, 49.0),
        (384, 50.0),
        (442, 51.0),
        (450, 50.0),
        (451, 51.0),
        (489, 52.0),
        (490, 51.0),
        (492, 52.0),
        (502, 51.0),
        (503, 52.0),
        (544, 53.0),
        (549, 52.0),
        (550, 53.0),
        (627, 54.0),
        (701, 55.0),
    )

    def _shown(self, estimate):
        """Replay the heat-up as the plugin does; return [(second, ETA shown), ...]."""
        readings = dict(self.CHANGES)
        actual = readings[0]
        history = deque(maxlen=60)
        countdown = Countdown(self.TARGET)
        shown = []
        for second in range(int(self.ARRIVAL_S)):
            actual = readings.get(second, actual)
            calculator.append_sample(history, (second, actual, self.TARGET))
            eta = countdown.update(second, estimate(history, self.TARGET))
            shown.append((second, eta))
        return shown

    def test_it_is_never_missing(self):
        """From the first estimate to the arrival there is always a countdown."""
        shown = self._shown(calculator.calculate_exponential_eta)
        first = next(second for second, eta in shown if eta is not None)
        self.assertLess(first, 70)
        self.assertEqual([s for s, eta in shown if s > first and eta is None], [])

    def test_it_moves_gradually(self):
        """After the first two minutes no second moves the arrival by more than 15 s."""
        shown = self._shown(calculator.calculate_exponential_eta)[120:]
        jumps = [abs(b[1] - a[1] + 1) for a, b in zip(shown, shown[1:])]
        self.assertLess(max(jumps), 15.0)

    def test_it_matches_the_arrival(self):
        """In the second half the ETA is right to within a minute."""
        for second, eta in self._shown(calculator.calculate_exponential_eta)[350:]:
            with self.subTest(second=second):
                self.assertAlmostEqual(eta, self.ARRIVAL_S - second, delta=60.0)
