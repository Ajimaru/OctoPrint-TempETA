# pylint: disable=line-too-long
"""Unit tests for the calculator module."""

import itertools
import math
import random
import time
from collections import deque
from unittest import TestCase

from octoprint_temp_eta import calculator


class TestCalculateLinearETA(TestCase):
    """Test cases for calculate_linear_eta function."""

    def test_insufficient_data_empty_history(self):
        """Test with empty history returns None."""
        history = deque()
        result = calculator.calculate_linear_eta(history, 60.0)
        self.assertIsNone(result)

    def test_insufficient_data_single_sample(self):
        """Test with single sample returns None."""
        history = deque([(time.time(), 20.0, 60.0)])
        result = calculator.calculate_linear_eta(history, 60.0)
        self.assertIsNone(result)

    def test_invalid_target_nan(self):
        """Test with NaN target returns None."""
        now = time.time()
        history = deque([(now - 1, 20.0, 60.0), (now, 22.0, 60.0)])
        result = calculator.calculate_linear_eta(history, float("nan"))
        self.assertIsNone(result)

    def test_invalid_target_inf(self):
        """Test with infinite target returns None."""
        now = time.time()
        history = deque([(now - 1, 20.0, 60.0), (now, 22.0, 60.0)])
        result = calculator.calculate_linear_eta(history, float("inf"))
        self.assertIsNone(result)

    def test_invalid_window_seconds(self):
        """Test with invalid window_seconds returns None."""
        now = time.time()
        history = deque([(now - 1, 20.0, 60.0), (now, 22.0, 60.0)])
        result = calculator.calculate_linear_eta(history, 60.0, window_seconds=-1.0)
        self.assertIsNone(result)

    def test_invalid_data_in_history(self):
        """Test that invalid data points are skipped."""
        now = time.time()
        history = deque(
            [
                (now - 10, 0.0, 60.0),
                (now - 9, float("nan"), 60.0),  # Invalid temp
                (now - 8, 4.0, 60.0),
                (now - 7, 6.0, 60.0),
                (now - 6, 8.0, 60.0),
                (now - 5, 10.0, 60.0),
                (now - 4, 12.0, 60.0),
                (now - 3, 14.0, 60.0),
                (now - 2, 16.0, 60.0),
                (now - 1, 18.0, 60.0),
                (now, 20.0, 60.0),
            ]
        )
        result = calculator.calculate_linear_eta(history, 60.0)
        # Should still work by skipping invalid data
        self.assertIsNotNone(result)

    def test_heating_linear(self):
        """Test linear heating calculation."""
        now = time.time()
        # Heating from 20°C to 60°C at 2°C/s
        history = deque(
            [
                (now - 10, 0.0, 60.0),
                (now - 9, 2.0, 60.0),
                (now - 8, 4.0, 60.0),
                (now - 7, 6.0, 60.0),
                (now - 6, 8.0, 60.0),
                (now - 5, 10.0, 60.0),
                (now - 4, 12.0, 60.0),
                (now - 3, 14.0, 60.0),
                (now - 2, 16.0, 60.0),
                (now - 1, 18.0, 60.0),
                (now, 20.0, 60.0),
            ]
        )
        result = calculator.calculate_linear_eta(history, 60.0)
        # Should be around 20 seconds (40°C remaining / 2°C/s)
        self.assertIsNotNone(result)
        assert result is not None
        self.assertGreater(result, 15.0)
        self.assertLess(result, 25.0)

    def test_already_at_target(self):
        """Test when already at target returns None."""
        now = time.time()
        history = deque(
            [
                (now - 2, 60.0, 60.0),
                (now - 1, 60.0, 60.0),
                (now, 60.0, 60.0),
            ]
        )
        result = calculator.calculate_linear_eta(history, 60.0)
        self.assertIsNone(result)

    def test_cooling_returns_none(self):
        """Test cooling (negative rate) returns None."""
        now = time.time()
        history = deque(
            [
                (now - 2, 62.0, 60.0),
                (now - 1, 61.0, 60.0),
                (now, 60.0, 60.0),
            ]
        )
        result = calculator.calculate_linear_eta(history, 65.0)
        self.assertIsNone(result)


class TestCalculateExponentialETA(TestCase):
    """Test cases for calculate_exponential_eta function."""

    def test_insufficient_data(self):
        """Test with insufficient data returns None."""
        history = deque()
        result = calculator.calculate_exponential_eta(history, 60.0)
        self.assertIsNone(result)

    def test_invalid_target_nan(self):
        """Test with NaN target returns None."""
        now = time.time()
        history = deque([(now - 1, 20.0, 60.0), (now, 22.0, 60.0)])
        result = calculator.calculate_exponential_eta(history, float("nan"))
        self.assertIsNone(result)

    def test_invalid_window_seconds(self):
        """Test with invalid window_seconds returns None."""
        now = time.time()
        history = deque([(now - 1, 20.0, 60.0), (now, 22.0, 60.0)])
        result = calculator.calculate_exponential_eta(history, 60.0, window_seconds=0.0)
        self.assertIsNone(result)

    def test_fallback_to_linear(self):
        """Test fallback to linear with minimal data."""
        now = time.time()
        # Only 4 samples - should fallback to linear
        history = deque(
            [
                (now - 3, 20.0, 60.0),
                (now - 2, 22.0, 60.0),
                (now - 1, 24.0, 60.0),
                (now, 26.0, 60.0),
            ]
        )
        result = calculator.calculate_exponential_eta(history, 60.0)
        # Should still get a result via fallback
        self.assertIsNotNone(result)
        assert result is not None

    def test_exponential_heating(self):
        """Test exponential heating calculation."""
        now = time.time()
        # Simulated exponential approach
        history = deque()
        for i in range(30):
            t = now - (30 - i)
            # Asymptotic approach: starts fast, slows down
            temp = 60.0 - 40.0 * (0.95**i)
            history.append((t, temp, 60.0))

        result = calculator.calculate_exponential_eta(history, 60.0)
        self.assertIsNotNone(result)
        assert result is not None
        self.assertGreater(result, 0.0)

    def test_constant_rate_heating(self):
        """A 1 C/s ramp shows no slow-down, so none is predicted."""
        history = deque((float(i), 20.0 + i, 60.0) for i in range(30))

        result = calculator.calculate_exponential_eta(history, 60.0)

        self.assertIsNotNone(result)
        self.assertAlmostEqual(result, 11.0, delta=0.5)  # 11 C remain

    def test_whole_ramp_counts_down(self):
        """No jump while a heater runs at full power for minutes.

        A curve that levels off just above the target does not describe a straight
        ramp, but the ETA once followed one: from 71 to 139 s with 69 s left.
        """
        noise = random.Random(1)
        for rate, target in ((1.6, 215.0), (0.3, 60.0)):
            history = deque()
            errors = []
            for i in range(int((target - 25.0) / rate)):
                temp = 25.0 + rate * i + noise.uniform(-0.05, 0.05)
                history.append((float(i), temp, target))
                if i >= 30:
                    result = calculator.calculate_exponential_eta(history, target)
                    assert result is not None
                    errors.append(abs(result - ((target - 25.0) / rate - i)))
            with self.subTest(rate=rate, target=target):
                self.assertLess(max(errors), 15.0)
                self.assertLess(sum(errors) / len(errors), 4.0)

    def test_noisy_exponential_heating(self):
        """The ETA of a known heating curve survives noise and a stray reading."""
        target, asymptote, tau = 50.0, 55.0, 30.0
        history = deque(
            (
                float(i),
                asymptote - 35.0 * math.exp(-i / tau) + (0.3 if i % 2 else -0.3),
                target,
            )
            for i in range(30)
        )
        expected = tau * math.log((asymptote - history[-1][1]) / (asymptote - target))

        for spike in (None, 65.0):
            with self.subTest(spike=spike):
                samples = history.copy()
                if spike is not None:
                    samples[8] = (8.0, spike, target)
                result = calculator.calculate_exponential_eta(samples, target)

                self.assertIsNotNone(result)
                self.assertAlmostEqual(result, expected, delta=3.0)


class TestCalculateCooldownLinearETA(TestCase):
    """Test cases for calculate_cooldown_linear_eta function."""

    def test_insufficient_data(self):
        """Test with insufficient data returns None."""
        history = deque()
        result = calculator.calculate_cooldown_linear_eta(history, 30.0)
        self.assertIsNone(result)

    def test_invalid_goal_nan(self):
        """Test with NaN goal returns None."""
        now = time.time()
        history = deque([(now - 1, 60.0), (now, 58.0)])
        result = calculator.calculate_cooldown_linear_eta(history, float("nan"))
        self.assertIsNone(result)

    def test_invalid_window_seconds(self):
        """Test with invalid window_seconds returns None."""
        now = time.time()
        history = deque([(now - 1, 60.0), (now, 58.0)])
        result = calculator.calculate_cooldown_linear_eta(
            history, 30.0, window_seconds=-10.0
        )
        self.assertIsNone(result)

    def test_invalid_data_in_history(self):
        """Test that invalid data points are filtered out."""
        now = time.time()
        history = deque(
            [
                (now - 10, 80.0),
                (float("inf"), 75.0),  # Invalid timestamp
                (now - 8, float("nan")),  # Invalid temp
                (now - 6, 70.0),
                (now - 4, 65.0),
                (now - 2, 60.0),
                (now, 55.0),
            ]
        )
        result = calculator.calculate_cooldown_linear_eta(history, 30.0)
        # Should still work by filtering invalid data
        self.assertIsNotNone(result)
        assert result is not None

    def test_cooldown_linear(self):
        """Test linear cooldown calculation when already below goal."""
        now = time.time()
        # Cooling from 80°C, already cooled down below 30°C goal
        history = deque()
        for i in range(60):
            t = now - (60 - i)
            temp = 80.0 - i
            history.append((t, temp))

        result = calculator.calculate_cooldown_linear_eta(history, 30.0)
        # Final temp is 80-59=21°C (i goes 0-59, last is 59)
        # Already below goal of 30°C, so should return None
        self.assertIsNone(result)

    def test_cooldown_in_progress(self):
        """Test cooldown calculation when still above goal."""
        now = time.time()
        # Cooling from 60°C at -0.5°C/s, goal 30°C
        history = deque()
        for i in range(40):
            t = now - (40 - i)
            temp = 60.0 - (i * 0.5)
            history.append((t, temp))

        result = calculator.calculate_cooldown_linear_eta(history, 30.0)
        # Final temp is 60 - (39 * 0.5) = 40.5°C (i goes 0-39, last is 39)
        # Goal is 30°C, rate -0.5°C/s, remaining ~10.5°C = ~21s
        self.assertIsNotNone(result)
        assert result is not None
        self.assertGreater(result, 0.0)

    def test_not_cooling_returns_none(self):
        """Test that heating during cooldown returns None."""
        now = time.time()
        history = deque(
            [
                (now - 2, 40.0),
                (now - 1, 41.0),
                (now, 42.0),
            ]
        )
        result = calculator.calculate_cooldown_linear_eta(history, 30.0)
        self.assertIsNone(result)


# A nozzle after a print: (seconds since switching off, temperature), 2026-12-05.
NOZZLE_COOLDOWN = (
    [(0, 213.1), (8, 191.1), (16, 177.8), (26, 166.0), (34, 158.2), (44, 149.2)]
    + [(52, 142.7), (62, 134.9), (70, 129.1), (78, 123.6), (88, 117.2), (98, 111.3)]
    + [(106, 106.9), (114, 102.9), (124, 98.0), (134, 93.6), (142, 90.3), (152, 86.4)]
    + [(160, 83.4), (168, 80.6), (178, 77.3), (188, 74.3), (196, 71.9), (204, 70.0)]
    + [(214, 67.6), (224, 65.4), (234, 63.3), (242, 61.6), (250, 60.0), (260, 58.0)]
    + [(270, 56.4), (280, 55.0), (290, 53.5), (298, 52.5), (302, 51.9)]
)


def _bed_cooldown(seconds, room=20.0):
    """A bed switched off at 95 C, as a sensor for whole degrees reports it."""
    n = calculator.COOLDOWN_EXPONENT
    start = (95.0 - room) ** (1 - n)
    # Such that 50 C are reached after half an hour.
    rate = ((50.0 - room) ** (1 - n) - start) / 1800.0
    return deque(
        (float(t), float(round(room + (start + rate * t) ** (1 / (1 - n)))))
        for t in range(0, seconds + 1, 5)
    )


class TestCalculateCooldownConvectionETA(TestCase):
    """Test cases for calculate_cooldown_convection_eta function."""

    def _eta(self, history, goal=50.0, room=20.0, window=120.0):
        return calculator.calculate_cooldown_convection_eta(
            deque(history), room, goal, window
        )

    def test_real_nozzle(self):
        """The first ETA is close already; a straight line showed a fifth of the time."""
        for count, allowed in ((6, 0.25), (9, 0.15), (15, 0.1), (22, 0.1), (28, 0.1)):
            history = NOZZLE_COOLDOWN[:count]
            left = 302 - history[-1][0]
            eta = self._eta(history, goal=51.9)
            self.assertAlmostEqual(eta, left, delta=max(5, allowed * left))

    def test_bed_that_reports_whole_degrees(self):
        """Single steps of the sensor do not throw the ETA off."""
        for seconds in range(300, 1500, 20):
            left = 1800 - seconds
            eta = self._eta(_bed_cooldown(seconds))
            self.assertAlmostEqual(eta, left, delta=0.15 * left + 30)

    def test_no_eta_before_two_degrees(self):
        """A single step says little about the rate."""
        self.assertIsNone(self._eta([(0, 95.0), (5, 95.0), (10, 94.0), (15, 94.0)]))
        self.assertIsNone(self._eta([]))

    def test_time_before_the_drop_does_not_count(self):
        """A bed stays warm for a while before its sensor sees it cool down."""
        late = [(t - 60, 95.0) for t in range(0, 60, 5)] + list(_bed_cooldown(300))
        self.assertAlmostEqual(self._eta(late), self._eta(_bed_cooldown(300)), delta=150)

    def test_standing_still_returns_none(self):
        """A head parked in a warm chamber does not get any cooler."""
        history = [(t, 80.0 - t / 4) for t in range(0, 84, 4)]
        history += [(t, 59.0) for t in range(84, 600, 4)]
        self.assertIsNone(self._eta(history))

    def test_warming_up_returns_none(self):
        """Warmed by its neighbour although switched off."""
        self.assertIsNone(self._eta([(t, 55.0 + t / 10) for t in range(0, 100, 5)]))

    def test_goal_reached_returns_none(self):
        """At or below the goal there is nothing left to count down."""
        self.assertIsNone(self._eta(NOZZLE_COOLDOWN, goal=60.0))

    def test_room_as_warm_as_the_goal(self):
        """The heater still gets there, it only takes its time."""
        eta = self._eta(NOZZLE_COOLDOWN, goal=30.0, room=35.0)
        self.assertGreater(eta, self._eta(NOZZLE_COOLDOWN, goal=30.0))
        self.assertLessEqual(eta, 24 * 3600)

    def test_stray_reading(self):
        """One wrong reading hardly moves the ETA."""
        history = list(NOZZLE_COOLDOWN[:20])
        expected = self._eta(history)
        history[12] = (history[12][0], 20.0)
        self.assertAlmostEqual(self._eta(history), expected, delta=0.1 * expected)

    def test_invalid_input(self):
        """Values that are no numbers give no ETA."""
        self.assertIsNone(self._eta(NOZZLE_COOLDOWN[:9], goal=math.nan))
        self.assertIsNone(self._eta(NOZZLE_COOLDOWN[:9], room=math.inf))
        self.assertIsNone(self._eta(NOZZLE_COOLDOWN[:9], window=0.0))


class TestCalculateCooldownExponentialETA(TestCase):
    """Test cases for calculate_cooldown_exponential_eta function."""

    def test_insufficient_data(self):
        """Test with insufficient data returns None."""
        history = deque()
        result = calculator.calculate_cooldown_exponential_eta(history, 20.0, 30.0)
        self.assertIsNone(result)

    def test_invalid_ambient_nan(self):
        """Test with NaN ambient returns None."""
        now = time.time()
        history = deque([(now, 60.0)])
        result = calculator.calculate_cooldown_exponential_eta(
            history, float("nan"), 30.0
        )
        self.assertIsNone(result)

    def test_invalid_goal_nan(self):
        """Test with NaN goal returns None."""
        now = time.time()
        history = deque([(now, 60.0)])
        result = calculator.calculate_cooldown_exponential_eta(
            history, 20.0, float("nan")
        )
        self.assertIsNone(result)

    def test_invalid_window_seconds(self):
        """Test with invalid window_seconds returns None."""
        now = time.time()
        history = deque([(now - 1, 60.0), (now, 58.0)])
        result = calculator.calculate_cooldown_exponential_eta(
            history, 20.0, 30.0, window_seconds=float("inf")
        )
        self.assertIsNone(result)

    def test_invalid_ambient_goal(self):
        """Test with goal below ambient returns None."""
        now = time.time()
        history = deque([(now, 60.0)])
        result = calculator.calculate_cooldown_exponential_eta(history, 30.0, 25.0)
        self.assertIsNone(result)

    def test_exponential_cooldown(self):
        """Test exponential cooldown calculation."""
        now = time.time()
        ambient = 20.0
        goal = 30.0

        # Simulate Newton's law of cooling: T(t) = T_ambient + (T_0 - T_ambient) *
        # e^(-t/tau)
        history = deque()
        t0_temp = 80.0

        for i in range(120):
            t = now - (120 - i)
            temp = ambient + (t0_temp - ambient) * (0.99**i)
            history.append((t, temp))

        result = calculator.calculate_cooldown_exponential_eta(
            history, ambient, goal, window_seconds=120.0
        )
        self.assertIsNotNone(result)
        assert result is not None
        self.assertGreater(result, 0.0)


class TestRealPrinterSamples(TestCase):
    """Regression tests built from samples captured on real printers.

    These runs exposed two defects: an exponential fit anchored on the target
    instead of the heater's steady state, and a two-point slope that made the
    countdown jump between updates.
    """

    # Heated bed, 27.6C -> 44.9C against a 50C target, ~2s sampling.
    # Measured rate over the final samples puts the true remaining time near
    # 19s; the target-anchored fit used to report 62-149s here.
    HEATED_BED_TARGET = 50.0
    HEATED_BED_SAMPLES = [
        (0.0, 27.56),
        (0.01, 27.56),
        (1.6, 27.49),
        (3.6, 28.66),
        (5.6, 30.03),
        (7.6, 31.37),
        (9.6, 32.53),
        (11.6, 34.03),
        (13.6, 34.9),
        (15.62, 35.86),
        (17.6, 36.54),
        (19.6, 37.2),
        (21.6, 38.04),
        (23.6, 38.66),
        (25.6, 39.34),
        (27.6, 40.2),
        (29.0, 40.2),
        (29.03, 40.78),
        (29.59, 41.09),
        (30.02, 41.09),
        (31.02, 41.37),
        (31.6, 41.53),
        (32.02, 41.63),
        (33.02, 42.08),
        (33.6, 42.13),
        (34.02, 42.38),
        (35.02, 42.78),
        (35.6, 42.84),
        (36.02, 43.0),
        (37.02, 43.16),
        (37.6, 43.3),
        (38.02, 43.59),
        (39.02, 43.89),
        (39.59, 43.94),
        (40.01, 44.27),
        (41.02, 44.2),
        (41.6, 44.6),
        (42.03, 44.59),
        (43.02, 44.84),
        (43.6, 44.88),
    ]

    def _history(self, upto=None):
        rows = self.HEATED_BED_SAMPLES[:upto]
        now = time.time()
        base = self.HEATED_BED_SAMPLES[0][0]
        return deque(
            (
                (
                    now - (self.HEATED_BED_SAMPLES[-1][0] - (t - base)),
                    temp,
                    self.HEATED_BED_TARGET,
                )
                for t, temp in rows
            ),
            maxlen=60,
        )

    def test_exponential_not_inflated_on_slow_bed(self):
        """Exponential ETA must stay near the measured remaining time."""
        history = self._history()
        result = calculator.calculate_exponential_eta(history, self.HEATED_BED_TARGET)
        self.assertIsNotNone(result)
        assert result is not None
        # True remaining ~19s. Anything past 40s is the old inflated fit.
        self.assertLess(result, 40.0)
        self.assertGreater(result, 5.0)

    def test_eta_decreases_as_bed_approaches_target(self):
        """Once the slow-down shows, the ETA trends downward; it never swings."""
        etas = []
        for upto in range(10, len(self.HEATED_BED_SAMPLES) + 1):
            result = calculator.calculate_exponential_eta(
                self._history(upto), self.HEATED_BED_TARGET
            )
            if result is not None:
                etas.append(result)
        self.assertGreater(len(etas), 10)
        self.assertLess(etas[-1], 0.8 * etas[len(etas) // 2])
        # No single update may more than double the countdown.
        for prev, cur in zip(etas, etas[1:]):
            self.assertLess(cur, max(prev * 2.0, prev + 10.0))

    def test_linear_eta_is_stable_between_updates(self):
        """Consecutive linear estimates must not swing.

        Measured on this run, the previous two-point slope moved the countdown
        by 2.1s on average between updates; the least-squares fit holds it
        under 1.5s. This is the property users actually see, so it is asserted
        on the unmodified samples rather than against injected noise.
        """
        etas = []
        for upto in range(10, len(self.HEATED_BED_SAMPLES) + 1):
            result = calculator.calculate_linear_eta(
                self._history(upto), self.HEATED_BED_TARGET
            )
            if result is not None:
                etas.append(result)

        self.assertGreater(len(etas), 20)
        jumps = [abs(b - a) for a, b in zip(etas, etas[1:])]
        mean_jump = sum(jumps) / len(jumps)
        self.assertLess(mean_jump, 1.5, msg=f"mean jump {mean_jump:.2f}s too large")
        self.assertLess(max(jumps), 6.0)


def _replay(samples, target, estimate, size=60):
    """Feed *samples* one by one as the plugin does; return [(time, estimate), ...]."""
    history = deque(maxlen=size)
    shown = []
    for ts, temp in samples:
        calculator.append_sample(history, (ts, temp, target))
        shown.append((ts, estimate(history, target)))
    return shown


def _largest_jump(shown):
    """Return the largest change between two estimates beyond the time that passed."""
    return max(
        abs(eta - prev_eta + (ts - prev_ts))
        for (prev_ts, prev_eta), (ts, eta) in zip(shown, shown[1:])
    )


ESTIMATORS = (calculator.calculate_linear_eta, calculator.calculate_exponential_eta)


class TestSlowWholeDegreeHeater(TestCase):
    """A chamber heated from 27 to 55 C, captured on a real printer.

    The sensor reports whole degrees, one of them takes 17 to 60 s, and the printer
    only sends a sample when some temperature changes. A window of 10 or 30 s holds one
    step, none, or no sample at all: the ETA was missing for three quarters of the time
    and jumped between 0:38 and 33 min.
    """

    TARGET = 55.0
    ARRIVAL_S = 1115.0
    # Seconds since the target was set, up to the last sample the plugin records.
    SAMPLES = (
        (7.3, 27.0),
        (11.6, 27.0),
        (17.1, 28.0),
        (20.4, 28.0),
        (24.1, 28.0),
        (27.9, 28.0),
        (32.1, 29.0),
        (36.1, 29.0),
        (39.4, 29.0),
        (44.9, 29.0),
        (53.9, 30.0),
        (56.4, 30.0),
        (62.2, 31.0),
        (65.4, 31.0),
        (75.2, 31.0),
        (77.5, 31.0),
        (80.5, 31.0),
        (83.7, 32.0),
        (90.3, 32.0),
        (97.3, 33.0),
        (101.8, 33.0),
        (119.3, 34.0),
        (122.6, 34.0),
        (126.6, 34.0),
        (133.1, 34.0),
        (138.4, 35.0),
        (163.4, 36.0),
        (169.0, 36.0),
        (175.0, 36.0),
        (184.5, 36.0),
        (189.5, 37.0),
        (195.5, 37.0),
        (202.3, 37.0),
        (213.6, 38.0),
        (246.7, 39.0),
        (249.7, 39.0),
        (275.8, 40.0),
        (311.8, 41.0),
        (340.9, 42.0),
        (380.0, 43.0),
        (423.1, 44.0),
        (447.2, 44.0),
        (461.7, 44.0),
        (509.3, 46.0),
        (546.4, 46.0),
        (550.4, 47.0),
        (554.7, 47.0),
        (567.2, 47.0),
        (619.6, 48.0),
        (622.6, 47.0),
        (635.6, 48.0),
        (656.7, 48.0),
        (661.7, 49.0),
        (690.0, 49.0),
        (713.1, 49.0),
        (720.8, 50.0),
        (735.4, 50.0),
        (755.9, 50.0),
        (785.8, 50.0),
    )

    def test_eta_is_never_missing(self):
        """Once the chamber gained its first degrees, every sample yields an ETA."""
        for estimate in ESTIMATORS:
            shown = _replay(self.SAMPLES, self.TARGET, estimate)
            missing = [ts for ts, eta in shown if ts > 45.0 and eta is None]
            with self.subTest(estimate=estimate.__name__):
                self.assertEqual(missing, [])

    def test_eta_does_not_jump(self):
        """A single degree may move the ETA, but not by a multiple of itself."""
        for estimate in ESTIMATORS:
            shown = _replay(self.SAMPLES, self.TARGET, estimate)
            shown = [row for row in shown if row[0] > 120.0 and row[1] is not None]
            with self.subTest(estimate=estimate.__name__):
                self.assertLess(_largest_jump(shown), 180.0)

    def test_eta_matches_the_arrival(self):
        """With the slow-down in view, the ETA is right to within two minutes."""
        shown = _replay(self.SAMPLES, self.TARGET, calculator.calculate_exponential_eta)
        for ts, eta in shown:
            if ts > 420.0:
                with self.subTest(ts=ts):
                    self.assertIsNotNone(eta)
                    self.assertAlmostEqual(eta, self.ARRIVAL_S - ts, delta=120.0)

    def test_history_spans_a_long_heat_up(self):
        """Sampled every 1.25 s, 60 samples would only cover the last 75 s."""

        def temp_at(ts):
            return 65.0 - 40.0 * math.exp(-ts / 700.0)

        arrival = 700.0 * math.log(40.0 / 10.0)
        samples = [(i * 1.25, round(temp_at(i * 1.25))) for i in range(560)]
        shown = _replay(samples, self.TARGET, calculator.calculate_exponential_eta)

        self.assertEqual([ts for ts, eta in shown if ts > 60.0 and eta is None], [])
        for ts, eta in shown:
            if ts > 400.0:
                with self.subTest(ts=ts):
                    self.assertAlmostEqual(eta, arrival - ts, delta=0.3 * (arrival - ts))


class TestBedNearTarget(TestCase):
    """A bed heated from 23 to 50 C, captured on a real printer.

    The controller slows down towards the target. The end value of the heating curve
    was picked from five fixed steps above the target; noise tipped the choice, and the
    ETA went from 32 to 55 to 67 to 31 s.
    """

    TARGET = 50.0
    ARRIVAL_S = 83.7  # within 1 C of the target
    SAMPLES = (
        (0.0, 23.35),
        (2.0, 23.76),
        (4.0, 25.52),
        (6.0, 26.75),
        (8.0, 28.18),
        (10.0, 29.28),
        (12.0, 30.29),
        (14.0, 31.46),
        (16.0, 32.25),
        (18.0, 33.03),
        (20.0, 34.14),
        (22.0, 34.8),
        (24.0, 35.55),
        (26.0, 36.26),
        (27.7, 36.26),
        (28.7, 37.15),
        (30.0, 37.52),
        (31.7, 38.16),
        (33.7, 38.75),
        (34.7, 39.12),
        (36.0, 39.4),
        (37.7, 40.05),
        (39.7, 40.53),
        (40.7, 40.69),
        (42.0, 40.97),
        (43.7, 41.29),
        (45.7, 41.79),
        (47.7, 42.32),
        (49.7, 42.75),
        (51.7, 43.1),
        (53.7, 43.54),
        (55.7, 44.02),
        (56.8, 44.37),
        (58.0, 44.59),
        (59.7, 44.84),
    )

    def test_eta_does_not_flip(self):
        """Noise moves the ETA by seconds, not by half a minute."""
        shown = _replay(self.SAMPLES, self.TARGET, calculator.calculate_exponential_eta)
        shown = [row for row in shown if row[0] >= 10.0]

        self.assertNotIn(None, [eta for _, eta in shown])
        self.assertLess(_largest_jump(shown), 12.0)

    def test_eta_is_close_to_the_arrival(self):
        """In the second half of the heat-up the ETA is right to within 15 s."""
        shown = _replay(self.SAMPLES, self.TARGET, calculator.calculate_exponential_eta)
        for ts, eta in shown:
            if ts >= 40.0:
                with self.subTest(ts=ts):
                    self.assertAlmostEqual(eta, self.ARRIVAL_S - ts, delta=15.0)


class TestHeatUpBoundaries(TestCase):
    """What must not end up in a window that reaches back for minutes."""

    def test_stalled_heater_has_no_eta(self):
        """A heater that stopped gaining temperature is not on its way."""
        rise = [(float(i), 30.0 + 0.2 * i) for i in range(100)]
        stall = [(100.0 + i, 50.0) for i in range(180)]
        for estimate in ESTIMATORS:
            shown = _replay(rise + stall, 60.0, estimate)
            with self.subTest(estimate=estimate.__name__):
                self.assertIsNotNone(shown[99][1])
                self.assertIsNone(shown[-1][1])

    def test_dead_time_before_the_rise_is_ignored(self):
        """The seconds before a bed starts to warm up say nothing about its rate."""
        flat = [(float(i), 25.0) for i in range(8)]
        rise = [(8.0 + i, 26.0 + i) for i in range(6)]
        for estimate in ESTIMATORS:
            shown = _replay(flat + rise, 60.0, estimate)
            with self.subTest(estimate=estimate.__name__):
                self.assertAlmostEqual(shown[-1][1], 29.0, delta=5.0)

    def test_an_earlier_heat_up_is_ignored(self):
        """After cooling down in between, only the current rise counts.

        Six degrees at a steady rate do not rule out a slow-down yet, so the exponential
        estimate may be somewhat longer.
        """
        first = [(float(i), 25.0 + 0.2 * i) for i in range(100)]
        second = [(220.0 + 2 * i, 32.0 + 0.1 * i) for i in range(60)]
        for estimate in ESTIMATORS:
            shown = _replay(first + second, 60.0, estimate)
            ts, eta = shown[-1]
            expected = (60.0 - second[-1][1]) / 0.05
            with self.subTest(estimate=estimate.__name__):
                self.assertAlmostEqual(eta, expected, delta=0.25 * expected)

    def test_a_wrong_reading_is_forgotten(self):
        """One glitch of the sensor hardly moves the ETAs that follow it."""
        cases = (TestSlowWholeDegreeHeater, TestBedNearTarget)
        for case, estimate, wrong in itertools.product(cases, ESTIMATORS, (0.0, 90.0)):
            clean = _replay(case.SAMPLES, case.TARGET, estimate)
            for index in range(15, len(case.SAMPLES) - 1, 5):
                samples = list(case.SAMPLES)
                samples[index] = (samples[index][0], wrong)
                shown = _replay(samples, case.TARGET, estimate)
                with self.subTest(
                    case=case.__name__,
                    estimate=estimate.__name__,
                    wrong=wrong,
                    index=index,
                ):
                    for (_, expected), (_, eta) in zip(
                        clean[index + 1 :], shown[index + 1 :]
                    ):
                        self.assertIsNotNone(eta)
                        self.assertAlmostEqual(eta, expected, delta=0.25 * expected)

    def test_raising_the_target_keeps_the_eta(self):
        """The last seconds still describe the heater after a target change."""
        history = deque(maxlen=60)
        for i in range(30):
            calculator.append_sample(history, (float(i), 50.0 + 3 * i, 150.0))
        for estimate in ESTIMATORS:
            samples = history.copy()
            calculator.append_sample(samples, (30.0, 140.0, 230.0))
            with self.subTest(estimate=estimate.__name__):
                self.assertAlmostEqual(estimate(samples, 230.0), 30.0, delta=3.0)


class TestAppendSample(TestCase):
    """A full history gets thinner instead of forgetting how the heat-up began."""

    def test_keeps_all_samples_while_there_is_room(self):
        """Nothing is dropped before the history is full."""
        history = deque(maxlen=10)
        for i in range(10):
            calculator.append_sample(history, (float(i), 20.0, 60.0))
        self.assertEqual([row[0] for row in history], [float(i) for i in range(10)])

    def test_thins_the_older_half_when_full(self):
        """Every second sample of the older half makes room for the new one."""
        history = deque(((float(i), 20.0, 60.0) for i in range(10)), maxlen=10)
        calculator.append_sample(history, (10.0, 20.0, 60.0))
        self.assertEqual(
            [row[0] for row in history], [0.0, 2.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
        )

    def test_keeps_the_first_sample_and_a_dense_end(self):
        """However long the heat-up takes, its start stays and the end is dense."""
        history = deque(maxlen=60)
        for i in range(1000):
            calculator.append_sample(history, (float(i), 20.0, 60.0))
        times = [row[0] for row in history]
        self.assertEqual(times[0], 0.0)
        self.assertEqual(times[-10:], [float(i) for i in range(990, 1000)])
        self.assertLessEqual(len(times), 60)


if __name__ == "__main__":
    import unittest

    unittest.main()
