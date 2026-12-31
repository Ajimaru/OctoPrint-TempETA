# ETA Calculation Algorithms

All ETA math lives in `octoprint_temp_eta/calculator.py`
as stateless module-level functions. The plugin class only selects the
algorithm, feeds it the per-heater history, passes the estimate through the
[countdown](#the-countdown) (except in ambient mode) and broadcasts the result — see
[Data flow](Development-Guide.md#data-flow).

There are five estimators:

| Function                             | Direction | Model                         | Window                            |
| ------------------------------------ | --------- | ----------------------------- | --------------------------------- |
| `calculate_linear_eta`               | Heating   | Constant rate (least squares) | 10 s, longer until it spans 5 °C  |
| `calculate_exponential_eta`          | Heating   | First-order exponential       | 10 s, longer until it spans 20 °C |
| `calculate_cooldown_convection_eta`  | Cooling   | Heat loss to the room         | 60 s, longer until it spans 10 °C |
| `calculate_cooldown_exponential_eta` | Cooling   | Newton's law of cooling       | 60 s                              |
| `calculate_cooldown_linear_eta`      | Cooling   | Constant rate (least squares) | 60 s                              |

All functions return the estimated seconds to target, or `None` when no
trustworthy estimate is possible. The plugin hides ETAs below one second, so
"almost there" never flickers a `0:00` countdown.

Heating history samples are `(timestamp, actual_temp, target_temp)` tuples;
cooldown history samples are `(timestamp, actual_temp)` tuples. Both are kept
in bounded `deque`s (see the `history_size` setting). Windows are anchored to
the **newest sample timestamp**, not the wall clock, so stale histories don't
silently shrink to zero usable samples.

## The heating window

Both heating estimators fit the samples of the current rise. No fixed time span suits
every heater: a nozzle gains 10 °C in a second, a chamber 1 °C in 40 s. Some printers also
report whole degrees only, and only when a temperature changed. Ten seconds then hold a
single step, which looks like a very fast heater, or no sample at all.

`_heating_rows` therefore walks back from the newest sample:

1. The last `window_seconds` (10 s) always count.
2. The window grows until it spans the rise the model needs: `LINEAR_FIT_RISE_C` (5 °C) or
   `CURVE_FIT_RISE_C` (20 °C), but at most `MAX_FIT_WINDOW_S` (15 min).
3. It ends early at a target change and at an earlier heat-up, which shows in readings
   above those that followed.
4. The seconds before the temperature starts to rise are cut off.

Before that, every reading becomes the median of itself and its two neighbours
(`_without_strays`). That leaves a steady rise as it is and removes a single wrong reading.

Both estimators return `None`

- until the heater has gained `MIN_RISE_C` (2 °C), because one step of a whole-degree
  sensor says little about its rate, and
- once it stalls, that is, gained no more than `STALL_RISE_C` (0.2 °C) in the time it
  usually needs for `STALL_DEGREES_C` (5 °C).

## Linear heating ETA

Selectable via `algorithm: "linear"`. Assumes a constant heating rate, fitted
by least-squares regression over the samples in the window.

### Theory

```text
rate = least-squares slope of T over t    (°C per second)
ETA  = (T_target - T_now) / rate
```

### How it works

`calculate_linear_eta(history, target, window_seconds=10.0)`:

1. Rejects non-finite targets and non-positive windows.
2. Takes the [heating window](#the-heating-window) and fits a line over **all** of its
   samples by least squares (`_heating_line`). An endpoint-only slope lets a single noisy
   reading, or a PID overshoot dip, swing the rate and make the countdown jump between
   updates; the regression damps that.
3. Takes the current temperature from the line, at most one sensor step (1 °C) off the
   median of the last three readings (`_near_reading`). The reading of a whole-degree
   sensor jumps, the line does not.
4. Requires the heater to actually be heating (fitted `rate > 0`) and below
   target; otherwise returns `None`.

### Strengths and limits

- **Simple** — works well for a nozzle and for the initial heating ramp, where the rate
  really is nearly constant.
- **Too short for a heater that slows down** — thermal losses grow with the temperature,
  which the linear model can't see. The countdown plateaus, or briefly rises, while the
  heater is still making progress.

## Exponential heating ETA

The default algorithm (`algorithm: "exponential"`). Models the slowdown near
the target as a first-order exponential approach:

```text
T(t) = T_end - (T_end - T_0) * e^(-t/tau)
```

where `tau` is the thermal time constant and `T_end` is the temperature the heater would
end up at. `T_end` is **not** the target: a heater driven to a target could go clearly
above it, or it would hardly ever arrive. Anchoring the fit on the target instead inflates
`tau` as the temperature closes in, and with it the ETA.

### How it works

`calculate_exponential_eta(history, target, window_seconds=10.0)`:

1. Takes the [heating window](#the-heating-window) and returns `None` under the same
   conditions as the linear estimate, or when the heater is at or above the target.
2. Returns `0.0` when no more than 0.5 °C remain.
3. Fits a curve for each of 41 time constants from 10 s to 45 min (`_heating_curves`). For
   a given `tau` the model is a straight line over `e^(-t/tau)`, so least squares yields
   `T_end` directly and measures the error in degrees. Curves that level off less than
   `MIN_END_MARGIN_C` (4 °C) above the target are left out.
4. Adds the straight line of the linear estimate as one more candidate. With fewer than
   6 samples it is the only one.
5. Averages the ETAs of all candidates, each weighted by how likely it makes the samples
   (`_blend`).

The average is what keeps the countdown steady. Until a heater slows down visibly, many
curves match its samples about equally well and still arrive minutes apart. Picking the
best match lets noise decide: with five fixed values for `T_end`, the ETA of a bed went from
32 to 55 to 67 to 31 s within a few updates.

### Accuracy

Median error of the ETA in the first and in the second half of two recorded heat-ups, which
are also part of the tests:

| Heat-up                                                   | Linear      | Exponential |
| --------------------------------------------------------- | ----------- | ----------- |
| Chamber, 27 to 55 °C in 19 min, reported in whole degrees | 63 % / 34 % | 51 % / 9 %  |
| Bed, 23 to 50 °C in 84 s                                  | 48 % / 24 % | 16 % / 18 % |

At the start of a heat-up nothing in the samples shows yet how much the heater will slow
down. The first ETAs are therefore too short, most of all for a chamber: after its first
4 °C the one above showed 9 min with 17 min to go. They get longer once the slow-down
shows.

## The countdown

The estimators know the samples of the moment, but not what they said before. With
a sensor that reports whole degrees, a single step moves the estimate for a chamber by
minutes, and while the reading swings between two degrees there may be no estimate at all.
`Countdown` in `octoprint_temp_eta/countdown.py` stands between them and the display, one
object per heat-up and per cool-down in threshold mode:

- It runs down on its own and moves towards each new estimate, so that it shows an average
  over the last fifth of the heating time so far (`AVERAGED_SHARE`). After 20 s of heating
  a nozzle, that is 4 s; after 10 min of heating a chamber, 2 min.
- The average is taken over the logarithms: an estimate of twice the real time and one of
  half of it cancel each other out.
- Without an estimate it runs on for the same fifth, at least `MIN_BRIDGE_S` (10 s). After
  that it ends, so a heater that stands still does not count down to zero.
- Below `MIN_ETA_S` (1 s) nothing is shown.

Effect on 10 recorded chamber heat-ups with the exponential estimate, compared with showing
every estimate as it is and hiding it in the last 5 °C:

|                                               | Without | With  |
| --------------------------------------------- | ------- | ----- |
| Time without an ETA after the first one       | 32 %    | 0 %   |
| Largest jump, on average                      | 240 s   | 42 s  |
| Mean error in the first half of the heat-up   | 191 s   | 214 s |
| Mean error in the second half                 | 58 s    | 28 s  |

## Convection cooldown ETA

Used in `cooldown_mode: "threshold"` — countdown to a fixed per-heater
temperature (e.g. "bed safe to touch at 40 °C").

A heater that is switched off loses its heat to the room, the slower the closer it gets.
Convection and radiation both grow a little faster than the temperature difference:

```text
dT/dt = -k * (T - T_room)^n        with n = 1.3
```

`(T - T_room)^(1-n)` then grows evenly over time.
`calculate_cooldown_convection_eta(cooldown_history, ambient_c, goal_c, window_seconds=60.0)`
fits a straight line to it by least squares and reads off when it gets to the goal:

1. The samples are chosen by the rules of [the heating window](#the-heating-window), upside
   down: the window grows until it spans 10 °C, the time before the first drop is left out,
   a single wrong reading is smoothed out, and there is no ETA before the heater lost 2 °C.
2. The current temperature comes from the fit, at most one degree off the reading, so a
   sensor for whole degrees does not make the ETA jump.
3. A heater that lost nothing in the time the next degree should have taken stands still,
   e.g. a parked head in a warm chamber → `None`.
4. The result is capped at 24 hours.

The room temperature is the lowest reading the plugin has seen while the heater was off,
between 10 and 25 °C. Until it has seen one, it is taken to be 25 °C. It does not need to be
exact: 5 °C more or less change the ETA by about 7 %.

Compared with a straight line, on 91 recorded cool-downs of nozzles (nearly all to about
50 °C, typically three minutes) and 17 of beds (to 41–51 °C, typically six minutes); medians:

|                                       | Nozzle, line | Nozzle, convection | Bed, line | Bed, convection |
| ------------------------------------- | ------------ | ------------------ | --------- | --------------- |
| Shown time compared with the real one | 46 %         | 90 %               | 83 %      | 95 %            |
| Mean error                            | 52 s         | 9 s                | 104 s     | 57 s            |
| Largest jump                          | 16 s         | 24 s               | 303 s     | 32 s            |

The jumps of a nozzle fall into its first seconds, when there is little to go by.

## Linear cooldown ETA

Stands in for the exponential estimator while that has fewer than 6 samples.

`calculate_cooldown_linear_eta(cooldown_history, goal_c, window_seconds=60.0)`
mirrors the linear heating estimator with inverted signs:

- The slope is fitted by least squares over the window (and the current
  temperature smoothed by median-of-three), matching the heating path, and
  must be meaningfully negative (`< -1e-3 °C/s`); a heater that only drifts is
  treated as "not cooling" and gets no ETA.
- The current temperature must still be above the goal.
- The result is capped at 24 hours.

## Exponential cooldown ETA

Used in `cooldown_mode: "ambient"` — countdown until the heater is "near
ambient". Passive cooling follows Newton's law of cooling:

```text
T(t) = T_ambient + (T_0 - T_ambient) * e^(-t/tau)
```

`calculate_cooldown_exponential_eta(cooldown_history, ambient_c, goal_c, window_seconds=60.0)`:

1. Requires `goal_c > ambient_c` (the goal must be reachable by passive
   cooling) and at least 4 samples; fewer than 6 samples in the window →
   falls back to the linear cooldown estimate.
2. Fits `ln(T - T_ambient)` over time, requiring at least 4 usable points, a
   negative slope, and a plausible time constant (`0 < tau <= 20000 s`).
3. Computes `ETA = tau * ln((T_now - T_ambient) / (goal - T_ambient))`,
   capped at 24 hours.

The ambient temperature comes from the `cooldown_ambient_temp` setting when
set; otherwise the plugin learns a baseline from the lowest temperature
observed while the heater is off (see `_get_cooldown_ambient_c` in
`__init__.py`).

## How the plugin drives the estimators

The plugin (not the calculator) decides _when_ an estimate is computed and
shown — see [Data flow](Development-Guide.md#data-flow) for the full pipeline:

- Heating samples are recorded only while the countdown of a heater is running. It starts
  when the heater is at least `threshold_start` degrees below its target and ends within
  0.2 °C of it. Holding at temperature records nothing, so the fit window always reflects
  an actual ramp, and a sensor swinging around the target starts no new countdown.
- A full history gets **thinner instead of shorter** (`append_sample`): every second sample
  of its older half makes room. Sampled once per second, the last 60 would only cover a
  minute, in which a chamber gains a degree or two. Thinned out, they reach back a minute
  and a half, and the first sample of the heat-up or cool-down stays.
- A heater that is switched on again starts with an empty history.
- Cooldown samples are kept in a **separate history** that is cleared on the
  heating → off transition, so old pre-heat data never pollutes the cooling
  fit.
- Between two updates the **browser counts down on its own**. Without news from the printer
  for the time the next degree should take, and at least 5 s, the countdown waits.
- ETAs under 1 second are suppressed, and heaters not present in the active
  printer profile are skipped entirely.

### Edge cases

- **Target changes mid-heat**: history is _not_ cleared. The last 10 s still describe the
  heater, so the ETA for the new target is there at once; anything older than that only
  counts if it belongs to the new target. The persistence backoff schedule is
  reset (`target_change`) so fresh data is persisted soon.
- **Stalled heating**: see [the heating window](#the-heating-window) → `None` → once the
  [countdown](#the-countdown) gives up waiting, the UI shows the idle state.
- **Overshoot / already there**: `remaining <= 0` → `None` (heating) or
  `T_now <= goal` → `None` (cooling).
- **Bad samples**: non-finite timestamps/temperatures are filtered out before
  fitting, a single wrong reading is smoothed out, and a math error in the exponential
  cooldown fit yields `None` instead of raising into OctoPrint's callback thread.

## Configuration

Real settings that influence the algorithms (see
[Configuration](Configuration.md) for the full list):

```yaml
plugins:
  temp_eta:
    algorithm: "exponential" # or "linear" (heating only)
    threshold_start: 5.0 # degrees below the target a countdown starts at (°C)
    update_interval: 1.0 # seconds between frontend updates
    history_size: 60 # samples kept per heater
    enable_cooldown_eta: true
    cooldown_mode: "threshold" # or "ambient"
    cooldown_fit_window_seconds: 120 # cooldown fit window, longer in threshold mode
    cooldown_ambient_temp: null # fixed ambient (ambient mode), else learned
```

## Performance

Both heating estimators run inside OctoPrint's temperature callback, once per
`update_interval` for every heater on its way to a target. They are pure Python, with no
numpy/scipy dependency. Measured on a Raspberry Pi 4 with a full history of 60 samples:

- **Linear**: 0.3 ms
- **Exponential**: 4 ms

The cooldown estimators take less than 0.5 ms.

## Testing

The estimators are pure functions, which keeps their tests trivial to write —
see [`tests/test_calculator.py`](https://github.com/Ajimaru/OctoPrint-TempETA/blob/main/tests/test_calculator.py):

```python
def test_heating_linear(self):
    """Constant 2 °C/s ramp, 30 °C remaining -> 15 s."""
    history = deque([(0.0, 20.0, 60.0), (5.0, 30.0, 60.0)])
    result = calculator.calculate_linear_eta(history, 60.0, window_seconds=10.0)
    self.assertAlmostEqual(result, 15.0, places=3)
```

See [Development Guide → Testing](Development-Guide.md#testing) for the full suite.

## References

- [Issue #469](https://github.com/OctoPrint/OctoPrint/issues/469) - Original request
- Newton's Law of Cooling - [Wikipedia](https://en.wikipedia.org/wiki/Newton%27s_law_of_cooling)
- Thermal time constant - [Wikipedia](https://en.wikipedia.org/wiki/Time_constant#Thermal_time_constant)

## Next steps

- [Code Reference][code-reference] – implementation details
- [Configuration](Configuration.md) – the algorithm and window settings

[code-reference]: https://github.com/Ajimaru/OctoPrint-TempETA/wiki/Code-Reference
