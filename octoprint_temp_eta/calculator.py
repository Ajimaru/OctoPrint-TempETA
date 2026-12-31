"""
Temperature ETA calculation algorithms.

This module provides pure calculation logic for estimating time remaining
until a printer heater reaches its target temperature or cools down.

All functions are stateless and independent of OctoPrint plugin mechanics,
making them easy to test and maintain.
"""

from __future__ import annotations

import logging
import math
from collections import deque

_LOG = logging.getLogger("octoprint_temp_eta")

# How far a heating fit looks back. A nozzle gains 10 C in a second, a chamber 1 C in
# 40 s, and some printers report whole degrees only: a fixed time span holds a clean
# ramp for one of them and a single step, or nothing, for the other. The window
# therefore grows until it spans this rise.
LINEAR_FIT_RISE_C = 5.0
CURVE_FIT_RISE_C = 20.0
MAX_FIT_WINDOW_S = 900.0

# One step of a sensor that reports whole degrees.
SENSOR_STEP_C = 1.0

# Differences between curves below this are noise, not a better match.
SENSOR_NOISE_C = 0.1

# No ETA before the heater gained two steps; a single one says little about its rate.
MIN_RISE_C = 2.0

# No ETA either once the temperature stands still, that is, gains no more than the
# second value in the time the heater usually needs for the first.
STALL_DEGREES_C = 5.0
STALL_RISE_C = 0.2

# A heater driven to a target would end up clearly above it, or it would hardly ever
# arrive. Curves that level off closer to the target are left out.
MIN_END_MARGIN_C = 4.0

# Time constants tried for a heating curve: 10 s (nozzle) to 45 min (chamber).
TIME_CONSTANTS_S = tuple(10.0 * 1.15**k for k in range(41))

# Like CURVE_FIT_RISE_C, for a cooling fit.
COOLDOWN_FIT_DROP_C = 10.0

# A heater loses heat to the room by convection and radiation. Both grow faster than the
# temperature difference: they go with its power of this. Measured on about 120
# cool-downs of nozzles and beds, on two printers.
COOLDOWN_EXPONENT = 1.3

# A room as warm as the goal would mean that the heater never gets there.
COOLDOWN_END_MARGIN_C = 2.0

# Longest cool-down ETA.
MAX_COOLDOWN_ETA_S = 24 * 3600.0


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _find_last_ts(pairs) -> float | None:
    """Return the largest finite timestamp from an iterable of (ts, temp, ...) rows."""
    last = None
    for row in pairs:
        ts = row[0]
        temp = row[1]
        if math.isfinite(ts) and math.isfinite(temp):
            last = ts if (last is None or ts > last) else last
    return last


def _filter_recent(pairs, cutoff: float):
    """Return rows from *pairs* with ts > cutoff and finite ts/temp, sorted by ts."""
    return sorted(
        (
            row
            for row in pairs
            if row[0] > cutoff and math.isfinite(row[0]) and math.isfinite(row[1])
        ),
        key=lambda x: x[0],
    )


def _dedupe_by_ts(rows):
    """Remove consecutive duplicate timestamps."""
    out = []
    prev = None
    for row in rows:
        if prev is not None and row[0] == prev:
            continue
        out.append(row)
        prev = row[0]
    return out


def _linear_regression(xs, ys):
    """Return (slope, intercept) from lists xs/ys, or None if degenerate."""
    n = len(xs)
    if n < 2:
        return None
    x_mean = sum(xs) / n
    y_mean = sum(ys) / n
    sxx = sum((x - x_mean) ** 2 for x in xs)
    sxy = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys))
    if sxx <= 0:
        return None
    slope = sxy / sxx
    return slope, y_mean - slope * x_mean


def _smoothed_last_temp(recent) -> float:
    """
    Current temperature as the median of the last few samples.

    A single spurious reading at the end of the window would otherwise shift
    the remaining distance and visibly jump the countdown. The median of three
    rejects such a spike while still tracking a genuine stall or dip.
    """
    # Only smooth with a full three samples: with two, the median of an even
    # tail returns the upper value, which on a monotonic ramp is the stale
    # older reading rather than the current temperature.
    if len(recent) < 3:
        return recent[-1][1]
    return sorted(row[1] for row in recent[-3:])[1]


def _without_strays(rows):
    """
    Replace every reading by the median of itself and its two neighbours.

    A steady rise stays as it is, a single wrong reading vanishes. The last reading has
    no neighbour to compare with and is kept.
    """
    temps = [row[1] for row in rows]
    temps[1:-1] = [sorted(temps[i - 1 : i + 2])[1] for i in range(1, len(temps) - 1)]
    return [(row[0], temp, row[2]) for row, temp in zip(rows, temps)]


def _heating_rows(history, window_seconds: float, min_rise_c: float):
    """
    Return the samples of the current rise that a heating fit is based on.

    The last *window_seconds* always count. Before them the window reaches back until
    it spans *min_rise_c* degrees, at most MAX_FIT_WINDOW_S. It ends at a target change
    and at an earlier heat-up, which shows in readings above those that followed. The
    time before the temperature starts to rise is cut off.
    """
    last_ts = _find_last_ts(history)
    if last_ts is None:
        return []
    longest = max(window_seconds, MAX_FIT_WINDOW_S)
    recent = _without_strays(_dedupe_by_ts(_filter_recent(history, last_ts - longest)))

    rows = []
    lowest = math.inf
    for row in reversed(recent):
        if last_ts - row[0] >= window_seconds and (
            row[2] != recent[-1][2] or recent[-1][1] - lowest >= min_rise_c
        ):
            break
        if row[1] > lowest + SENSOR_STEP_C:
            break  # an earlier heat-up
        lowest = min(lowest, row[1])
        rows.append(row)
    rows.reverse()

    start = max(
        index for index, row in enumerate(rows) if row[1] <= lowest + SENSOR_STEP_C / 2
    )
    return rows[start:]


def _near_reading(fitted: float, rows) -> float:
    """
    Current temperature: the fitted one, at most one sensor step off the reading.

    The reading of a whole-degree sensor jumps, the fit does not. The limit is for
    heaters whose rate changes faster than a fit over the window can follow.
    """
    reading = _smoothed_last_temp(rows)
    return min(max(fitted, reading - SENSOR_STEP_C), reading + SENSOR_STEP_C)


def _heating_line(rows, window_seconds: float):
    """
    Fit a straight line to *rows*.

    Returns (rate, current temperature, mean squared error), or None when the heater
    is not heating or has stopped gaining temperature.
    """
    if len(rows) < 2 or rows[-1][1] - rows[0][1] < MIN_RISE_C:
        return None
    last_ts, last_temp = rows[-1][:2]
    xs = [row[0] - last_ts for row in rows]
    ys = [row[1] for row in rows]
    fit = _linear_regression(xs, ys)
    if fit is None or fit[0] <= 0:
        return None
    rate, now = fit

    still = max(window_seconds, STALL_DEGREES_C / rate)
    before = [row[1] for row in rows if last_ts - row[0] >= still]
    if before and last_temp - before[-1] <= STALL_RISE_C:
        return None

    error = sum((y - rate * x - now) ** 2 for x, y in zip(xs, ys)) / len(rows)
    return rate, _near_reading(now, rows), error


def _heating_curves(rows, target: float):
    """
    Fit T(t) = end - (end - start) * e^(-t/tau) to *rows* for every time constant.

    For a given tau the curve is a straight line over e^(-t/tau), so least squares
    gives its end value directly, measured in degrees.

    Returns [(mean squared error, seconds to *target*), ...] for the curves that reach
    the target.
    """
    xs = [row[0] - rows[0][0] for row in rows]
    ys = [row[1] for row in rows]
    curves = []
    for tau in TIME_CONSTANTS_S:
        decay = [math.exp(-x / tau) for x in xs]
        fit = _linear_regression(decay, ys)
        if fit is None:
            continue
        slope, end = fit
        now = _near_reading(end + slope * decay[-1], rows)
        if slope >= 0 or end < target + MIN_END_MARGIN_C or now >= target:
            continue
        error = sum((y - slope * d - end) ** 2 for d, y in zip(decay, ys)) / len(rows)
        curves.append((error, tau * math.log((end - now) / (end - target))))
    return curves


def _blend(candidates, samples: int) -> float:
    """
    Average the ETAs of *candidates*, each weighted by its likelihood.

    Until a heater slows down visibly, many curves match its samples about equally well
    and still arrive minutes apart. Picking the best match lets noise decide, and the
    ETA flips; the average moves gradually. It is taken over the logarithms, as the
    candidates differ by factors.
    """
    noise = SENSOR_NOISE_C**2
    best = min(error for error, _ in candidates) + noise
    weights = [((error + noise) / best) ** (-samples / 2) for error, _ in candidates]
    logs = [math.log(max(eta, 0.1)) for _, eta in candidates]
    return math.exp(sum(w * v for w, v in zip(weights, logs)) / sum(weights))


def _validate_scalar(value: float) -> bool:
    return math.isfinite(value)


def _validate_window(window_seconds: float) -> bool:
    return math.isfinite(window_seconds) and window_seconds > 0


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def append_sample(history: deque, sample: tuple) -> None:
    """
    Append *sample*, thinning out the older half of a full *history*.

    A full deque would drop its oldest sample. Sampled every second, 60 of them cover
    one minute, in which a chamber gains a degree or two. Dropping every second sample
    of the older half instead reaches back a minute and a half and keeps the start of the
    heat-up, with the recent end untouched.

    Args:
        history: Deque with a maximum length, changed in place
        sample: (timestamp, actual_temp, target_temp) tuple
    """
    if len(history) == history.maxlen:
        rows = list(history)
        half = len(rows) // 2
        history.clear()
        history.extend(rows[:half:2] + rows[half:])
    history.append(sample)


def calculate_linear_eta(
    history: deque, target: float, window_seconds: float = 10.0
) -> float | None:
    """
    Calculate ETA assuming constant heating rate.

    Estimates the heating rate by least-squares regression over the samples of the
    current rise and extrapolates linearly to the target.

    Args:
        history: Deque of (timestamp, actual_temp, target_temp) tuples
        target: Target temperature in degrees
        window_seconds: Shortest time window for the rate (default: 10s); it grows
            until it spans LINEAR_FIT_RISE_C

    Returns:
        Estimated seconds to target, or None if insufficient data
        or the heater is not heating within the window
    """
    if not _validate_scalar(target) or not _validate_window(window_seconds):
        return None

    rows = _heating_rows(history, window_seconds, LINEAR_FIT_RISE_C)
    line = _heating_line(rows, window_seconds)
    if line is None:
        return None

    rate, now, _error = line
    if now >= target:
        return None
    return (target - now) / rate


def calculate_exponential_eta(
    history: deque, target: float, window_seconds: float = 10.0
) -> float | None:
    """
    Calculate ETA accounting for thermal asymptotic behavior.

    Uses exponential model: T(t) = T_end - (T_end - T_0) * e^(-t/tau)
    Averages over all curves that match the samples, a straight line among them. With
    few samples only the line is left.

    Args:
        history: Deque of (timestamp, actual_temp, target_temp) tuples
        target: Target temperature in degrees
        window_seconds: Shortest time window for the fit (default: 10s); it grows
            until it spans CURVE_FIT_RISE_C

    Returns:
        Estimated seconds to target, or None if insufficient data
        or the heater is not heating within the window
    """
    if not _validate_scalar(target) or not _validate_window(window_seconds):
        return None

    rows = _heating_rows(history, window_seconds, CURVE_FIT_RISE_C)
    line = _heating_line(rows, window_seconds)
    if line is None:
        return None

    remaining = target - rows[-1][1]
    if remaining <= 0:
        return None
    if remaining <= 0.5:
        return 0.0

    rate, now, error = line
    candidates = [(error, (target - now) / rate)] if now < target else []
    if len(rows) >= 6:
        candidates += _heating_curves(rows, target)
    if not candidates:
        return None
    return _blend(candidates, len(rows))


def calculate_cooldown_linear_eta(
    cooldown_history: deque, goal_c: float, window_seconds: float = 60.0
) -> float | None:
    """
    Linear cooldown ETA from recent slope.

    Estimates the cooling rate by least-squares regression over all samples
    within the recent time window and extrapolates linearly to the goal. The
    result is capped at 24 hours.

    Args:
        cooldown_history: Deque of (timestamp, temp) tuples
        goal_c: Target cooldown temperature in degrees
        window_seconds: Time window for fit (default: 60s)

    Returns:
        Estimated seconds to goal, or None if insufficient data
        or the heater is not cooling within the window
    """
    if not _validate_scalar(goal_c) or not _validate_window(window_seconds):
        return None
    if not cooldown_history:
        return None

    last_ts = _find_last_ts(cooldown_history)
    if last_ts is None:
        return None

    recent = _filter_recent(cooldown_history, last_ts - window_seconds)
    if len(recent) < 2:
        return None

    t0 = recent[0][0]
    temp_now = _smoothed_last_temp(recent)

    # Least-squares over the window, matching the heating path: a single noisy
    # reading should not swing the cooldown countdown between updates.
    fit = _linear_regression([row[0] - t0 for row in recent], [row[1] for row in recent])
    if fit is None:
        return None

    slope = fit[0]
    if slope >= -1e-3:
        return None

    remaining = temp_now - goal_c
    if remaining <= 0:
        return None

    eta = remaining / (-slope)
    if not math.isfinite(eta) or eta < 0:
        return None

    return float(min(eta, 24 * 3600))


def calculate_cooldown_convection_eta(
    cooldown_history: deque,
    ambient_c: float,
    goal_c: float,
    window_seconds: float = 60.0,
) -> float | None:
    """
    Cooldown ETA from the heat a heater loses to the room.

    Models the cooling rate as dT/dt = -k * (T - T_ambient)^n with n = COOLDOWN_EXPONENT.
    (T - T_ambient)^(1-n) then grows evenly over time, so least squares over the window
    gives k, and the time to the goal follows from the same straight line.

    Args:
        cooldown_history: Deque of (timestamp, temp) tuples
        ambient_c: Temperature of the room in degrees
        goal_c: Target cooldown temperature in degrees
        window_seconds: Shortest time window for the fit (default: 60s); it grows until
            it spans COOLDOWN_FIT_DROP_C

    Returns:
        Estimated seconds to goal, or None if insufficient data
        or the heater is not cooling within the window
    """
    if not (_validate_scalar(ambient_c) and _validate_scalar(goal_c)):
        return None
    if not _validate_window(window_seconds):
        return None

    # Upside down, a cool-down is a heat-up: the same rules find its samples and tell
    # whether it goes on.
    mirrored = [(row[0], -row[1], 0.0) for row in cooldown_history]
    mirrored = _heating_rows(mirrored, window_seconds, COOLDOWN_FIT_DROP_C)
    if _heating_line(mirrored, window_seconds) is None:
        return None
    rows = [(ts, -temp) for ts, temp, _ in mirrored]

    ambient = min(ambient_c, goal_c - COOLDOWN_END_MARGIN_C)
    power = 1.0 - COOLDOWN_EXPONENT

    def evened(temp: float) -> float:
        return max(temp - ambient, SENSOR_NOISE_C) ** power

    last_ts = rows[-1][0]
    fit = _linear_regression(
        [ts - last_ts for ts, _ in rows], [evened(temp) for _, temp in rows]
    )
    if fit is None or fit[0] <= 0 or fit[1] <= 0:
        return None
    rate, now = fit

    temp_now = _near_reading(ambient + now ** (1.0 / power), rows)
    if temp_now <= goal_c:
        return None

    # Standing still: nothing lost in the time the next degree should have taken.
    degrees_per_s = rate / -power * evened(temp_now) ** (COOLDOWN_EXPONENT / power)
    still = max(window_seconds, 1.0 / degrees_per_s)
    before = [temp for ts, temp in rows if last_ts - ts >= still]
    if before and before[-1] - rows[-1][1] <= STALL_RISE_C:
        return None
    return min((evened(goal_c) - evened(temp_now)) / rate, MAX_COOLDOWN_ETA_S)


def _cooldown_exponential_fit(recent, ambient_c: float, goal_c: float, epsilon: float):
    """
    Fit Newton's law of cooling to *recent* (ts, temp) samples.

    Returns eta in seconds, or None if the fit is degenerate.
    """
    t0 = recent[0][0]
    xs = []
    ys = []
    for ts, temp in recent:
        delta = temp - ambient_c
        if delta <= epsilon:
            continue
        x = ts - t0
        if x < 0:
            continue
        xs.append(x)
        ys.append(math.log(delta))

    if len(xs) < 4:
        return None

    result = _linear_regression(xs, ys)
    if result is None:
        return None

    slope, _ = result
    if slope >= -1e-4:
        return None

    tau = -1.0 / slope
    if tau <= 0 or tau > 20000:
        return None

    temp_now = recent[-1][1]
    numerator = temp_now - ambient_c
    denominator = goal_c - ambient_c
    if numerator <= 0 or denominator <= 0:
        return None

    eta = tau * math.log(numerator / denominator)
    if not math.isfinite(eta) or eta < 0:
        return None

    return float(min(eta, 24 * 3600))


def calculate_cooldown_exponential_eta(
    cooldown_history: deque,
    ambient_c: float,
    goal_c: float,
    window_seconds: float = 60.0,
) -> float | None:
    """
    Exponential cooldown ETA (Newton's law of cooling).

    Models cooldown as: T(t) = T_ambient + (T_0 - T_ambient) * e^(-t/tau)
    """
    if not (_validate_scalar(ambient_c) and _validate_scalar(goal_c)):
        return None
    if not _validate_window(window_seconds):
        return None
    if goal_c <= ambient_c:
        return None
    if not cooldown_history or len(cooldown_history) < 4:
        return None

    last_ts = _find_last_ts(cooldown_history)
    if last_ts is None:
        return None

    recent = _filter_recent(cooldown_history, last_ts - window_seconds)
    if len(recent) < 6:
        return calculate_cooldown_linear_eta(cooldown_history, goal_c, window_seconds)

    if recent[-1][1] <= goal_c:
        return None

    try:
        return _cooldown_exponential_fit(recent, ambient_c, goal_c, epsilon=0.5)
    except (ValueError, ArithmeticError) as exc:
        _LOG.debug("Exponential ETA math error: %s", exc)
        return None
