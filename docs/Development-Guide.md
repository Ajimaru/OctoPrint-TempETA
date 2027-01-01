# Development Guide

How Temperature ETA is built and how to work on it. Function-level documentation generated
from the docstrings and JSDoc comments is on the [Code Reference][code-reference] page; the
ETA math is on the [Algorithms](Algorithms.md) page.

## Setup

```bash
git clone https://github.com/Ajimaru/OctoPrint-TempETA.git
cd OctoPrint-TempETA
python -m venv .venv && source .venv/bin/activate
pip install -e ".[develop]"
pip install OctoPrint                         # optional: only to run the plugin locally (octoprint serve); the tests don't need it
pre-commit install

pytest                                        # tests
pytest --cov=octoprint_temp_eta               # with coverage
node --test tests/js/*.test.js                # JavaScript tests, needs only Node.js
pre-commit run --all-files
```

`pre-commit run --all-files` reports `don't commit to branch` as **Failed** while `main`,
`master`, `dev` or `testing` is checked out: the `no-commit-to-branch` hook blocks direct
commits to those branches on purpose. Work on a feature branch, or skip that hook for a
one-off check: `SKIP=no-commit-to-branch pre-commit run --all-files`.

Python lines are limited to 90 characters, comments, docstrings and strings included
(`ruff.toml`, `.flake8` and `.editorconfig` agree). The `ruff-check` hook and CI reject
longer lines, and `ruff format` does not wrap comments or strings, so break those by hand:
long strings by implicit concatenation, long dict values in parentheses. `# noqa: E501` is
only for what cannot be broken, such as URLs, long regexes or hex test data.

Every module, public class, function and method needs a docstring, and every named
JavaScript function, class and method a JSDoc block: they are what the
[Code Reference][code-reference] shows. The `check-code-docs` hook and CI reject code
without them; anonymous callbacks passed as object properties (`success:`, `read:`, ...)
are exempt. Check the whole plugin with `python .github/scripts/check_code_docs.py`.

CI runs the tests on OctoPrint 1.x and 2.x with every supported Python version (3.9–3.15).

## Project layout

| Path                                          | Responsibility                                                                  |
| --------------------------------------------- | ------------------------------------------------------------------------------- |
| `octoprint_temp_eta/__init__.py`              | Plugin: printer callback, history, ETA broadcast, persistence, settings, SimpleAPI. |
| `octoprint_temp_eta/calculator.py`            | Stateless ETA estimators (linear and exponential, heating and cool-down).       |
| `octoprint_temp_eta/countdown.py`             | Evens out the heating estimates and bridges missing ones.                       |
| `octoprint_temp_eta/mqtt_publisher.py`        | Per-heater MQTT publishing and state-change detection.                          |
| `octoprint_temp_eta/mqttcore.py`              | Shared MQTT plumbing; identical in Spool Manager Extended and Maintenance Manager Pro Plus. |
| `octoprint_temp_eta/static/js/temp_eta.js`    | Knockout view model: navbar, sidebar, tab, graphs, sounds, toasts, settings validation. |
| `octoprint_temp_eta/static/js/temp_eta-mqtt.js` | The shared MQTT settings tab.                                                 |
| `octoprint_temp_eta/static/js/settings_help.js` | The "?" icons with help texts in the settings (`help()` macro in the template). |
| `octoprint_temp_eta/static/js/temp_eta.docs.js` | Type definitions for the documentation; not loaded by OctoPrint.             |
| `octoprint_temp_eta/static/less/`, `css/`     | LESS source and the compiled stylesheet that ships.                             |
| `tests/`                                      | pytest suite: calculator, MQTT, plugin behaviour.                               |
| `tests/js/`                                   | Node.js tests: the view model.                                                  |
| `translations/`                               | Babel catalogs (see `translations/README.txt`).                                 |

The shipped stylesheet is the pre-compiled `css/temp_eta.css`, because OctoPrint only
compiles LESS when a compiler is present. After editing the LESS source, regenerate it with
`npx less octoprint_temp_eta/static/less/temp_eta.less octoprint_temp_eta/static/css/temp_eta.css`.

## Architecture

```mermaid
graph TD
    A[OctoPrint Start] --> B[Plugin Initialize]
    B --> C[Load Settings]
    C --> D[Start Temperature Monitoring]
    D --> E{Temperature Changed?}
    E -->|Yes| F[Calculate ETA]
    E -->|No| E
    F --> G[Update UI]
    G --> H{MQTT Enabled?}
    H -->|Yes| I[Publish MQTT]
    H -->|No| E
    I --> E
```

## OctoPrint integration

- **PrinterCallback** is the data source: `on_after_startup` registers the plugin with
  `self._printer.register_callback(self)`, and `on_printer_add_temperature` receives every
  temperature report (about 2 Hz). Exceptions must never escape this path, because it runs
  on OctoPrint's printer communication thread.
- **StartupPlugin:** register the callback, restore the history of the active printer
  profile, set up the MQTT publisher and announce discovery.
- **TemplatePlugin:** navbar, sidebar, tab and settings; template autoescaping is on.
- **SettingsPlugin:** `get_settings_defaults()` is the single source of all keys;
  `on_settings_save` sanitises the payload before OctoPrint stores it. There is no settings
  versioning; new keys get their defaults.
- **EventHandlerPlugin:** `Disconnected`, `Error` and `Shutdown` persist the history and
  clear the ETAs.
- **SimpleApiPlugin:** see [API](#api).

## Data flow

This page describes how data flows through the OctoPrint-TempETA plugin.
The entry point is `on_printer_add_temperature` in
`octoprint_temp_eta/__init__.py` — the plugin registers itself as an
`octoprint.printer.PrinterCallback` (see
[OctoPrint Integration](#octoprint-integration)).

### Temperature Update Flow

```mermaid
sequenceDiagram
    participant Printer
    participant OctoPrint
    participant Plugin
    participant Calculator
    participant Frontend
    participant MQTT

    Printer->>OctoPrint: Temperature report
    OctoPrint->>Plugin: on_printer_add_temperature (~2Hz)

    Plugin->>Plugin: enabled? profile switch?
    Plugin->>Plugin: record history samples (under lock)

    alt update_interval elapsed
        Plugin->>Calculator: heating/cooldown ETA per heater
        Calculator-->>Plugin: seconds or None
        Plugin->>Plugin: hidden while printing? leave the ETA out
        Plugin->>Frontend: eta_update messages (WebSocket)
        opt MQTT enabled
            Plugin->>MQTT: publish (per-heater throttle)
        end
        Plugin->>Plugin: maybe persist history (backoff)
    end
```

### Step by step

#### 1. Guards

Each callback first checks, in order:

- `enabled` setting — disabled means nothing is recorded or sent.
- **Profile switch** — if the active printer profile changed, the previous
  profile's history is persisted and the in-memory history replaced (empty on
  runtime switches; restored from disk on startup).

#### 2. History recording (under `self._lock`)

For every heater entry in the callback data (any `Mapping`, so frozendict
printer state works too):

- **Active target** (`target > 0`): a `(timestamp, actual, target)` sample is
  appended to the heating history — but only while the countdown of the heater is running
  (`_is_counting_down`): from at least `threshold_start` below the target until it is
  within 0.2 °C of it. This keeps the fit window full of actual ramp data. When a heater is
  switched on again, its heating history starts empty.
- **Target off** (`target <= 0`): a `(timestamp, actual)` sample goes to the
  separate **cooldown history**. On the heating→off transition that history
  is cleared first, so the cooling fit never sees pre-heat samples. While
  off, the plugin also learns a per-heater ambient baseline (lowest observed
  temperature), the room temperature the cooldown estimators work with.

Both histories are bounded deques (`history_size` samples). They get thinner when they are
full (`calculator.append_sample`), so they reach back further.

#### 3. Update gate

A shared cadence gate (checked atomically) allows one broadcast round per
`update_interval` seconds — concurrent callbacks can't double-broadcast.

#### 4. ETA calculation and broadcast

`_calculate_and_broadcast_eta` builds one payload per profile-supported
heater (see [Algorithms](Algorithms.md) for the math):

- heating: `calculate_linear_eta` or `calculate_exponential_eta` per the
  `algorithm` setting, only while the countdown of the heater is running; its `Countdown`
  object evens the estimates out
- cooling: `calculate_cooldown_convection_eta` in threshold mode, evened out by a `Countdown`
  as well, or `calculate_cooldown_exponential_eta` in ambient mode
- ETAs under 1 s are suppressed

Payloads are built under the lock but **sent outside it** to keep the
critical section small:

```python
{
    "type": "eta_update",
    "heater": "tool0",
    "eta": 120.0,  # seconds, or None (clears the countdown)
    "eta_kind": "heating",  # "heating" | "cooling" | None
    "eta_hidden": False,  # True: no ETA because of suppress_while_printing
    "target": 200.0,
    "actual": 25.0,
    "cooldown_target": None,
    "cooldown_mode": None,  # "threshold" | "ambient" | None
}
```

Updates are always sent — a `None` ETA tells the frontend to clear stale
countdowns. With `suppress_while_printing` on and a print job active only the ETA is left
out: samples and estimates go on, so the history graph and MQTT keep their temperatures and
the ETA is right at once after the print. The frontend then shows its note and stays silent.

#### 5. MQTT publish (optional)

Each payload is also handed to the `MqttPublisher`, which forwards messages
through the OctoPrint-MQTT plugin's `mqtt_publish` helper. It applies its own
**per-heater** `mqtt_publish_interval` throttle, detects state transitions
(`heating` / `cooling` / `at_target` / `cooled_down`) and publishes to:

```text
{active_topic}/{heater}/eta
{active_topic}/{heater}/state_change   (only on transitions)
```

The payload formats are on the [MQTT](MQTT.md) page.

#### 6. History persistence

The heating history is persisted per printer profile to
`history_<profile>.json` in the plugin's data folder, so a restart during a
long heat-up doesn't lose the fit data:

- Writes are scheduled with **exponential backoff** (`persist_backoff_*`
  settings: first write after 60 s, doubling to a 300 s cap) to protect SD
  cards; phase transitions (heat start/end, target change, disconnect) reset
  the schedule.
- Writes are atomic (tmp file + `replace`) and size-capped
  (`persist_max_json_bytes`, oldest samples trimmed first).
- A dirty flag plus epoch counter ensures a persist never clears the dirty
  state of samples that arrived mid-write.
- On load, samples older than 15 min are discarded — the estimators look back no further
  (`MAX_FIT_WINDOW_S`).

On `Disconnected` / `Error` / `Shutdown` events the current history is
persisted, then in-memory histories and frontend ETAs are cleared.

### Frontend Data Flow

```mermaid
graph LR
    A[WebSocket message] --> B[onDataUpdaterPluginMessage]
    B --> C{type}
    C -->|eta_update| D[register heater lazily + update observables]
    C -->|history_reset| E[clear client-side graph buffers]
    C -->|settings_reset| F[refresh settings view model]
    D --> G[sound / toast alerts on transitions]
    D --> H[record graph history + render Flot chart]
```

Heaters are registered dynamically the first time a message mentions them —
nothing is hard-coded to tool0/bed/chamber. Each heater gets Knockout
observables (`eta`, `etaKind`, `actual`, `target`, `cooldownTarget`,
`startTemp`, `startTarget`); observables are only written when the value
actually changed to avoid redundant re-renders. Progress bars derive their
percentage from the captured `startTemp → target` span.

A timer lets the countdowns run on between two updates (`_tickCountdowns`), because some
printers only report a temperature that changed. It starts from the last `eta_update`, waits
when none arrives for the time one degree should take, and never ends a countdown: only the
server does, so sounds and toasts are not affected.

The historical graph keeps its own client-side sample buffer (pruned to the
configured window with a moving start index instead of `shift()`), rendered
via OctoPrint's bundled Flot at most once per second per heater. The values shown
for the point under the mouse (`_placeGraphPoint`) are placed again after every
redraw, because the graph moves on while the mouse rests.


### Error Handling

The guiding rule is that the temperature callback must never raise into
OctoPrint's printer thread:

- Non-numeric `actual` values skip the sample; non-numeric `target` values
  (e.g. `"off"`) are treated as 0 (cooldown).
- Estimator-internal math errors degrade to the simpler estimator or `None`
  (see [Algorithms](Algorithms.md)).
- MQTT publish failures are logged and dropped; the broker connection belongs to
  OctoPrint-MQTT, and after a reconnect the last ETA of every heater is sent again.
- Persistence failures are logged at debug level and retried on the next
  scheduled persist.

### Thread Safety

OctoPrint may deliver callbacks from worker threads, so shared state is
guarded by dedicated `threading.Lock`s with strict nesting rules:

- `self._lock` — heating/cooldown histories and the active profile id.
- `self._persist_state_lock` — persistence backoff schedule and the update
  cadence gate; never held together with `self._lock`.
- `self._profile_switch_lock` — serializes the persist → id-swap →
  history-replace sequence on profile switches.

The MQTT wrapper has its own internal lock; message payloads are immutable
snapshots by the time they leave the plugin lock.


## API

`GET /api/plugin/temp_eta` returns the MQTT state for the settings dialog:

```json
{
  "mqtt_available": true,
  "mqtt_enabled": false,
  "mqtt_status": {},
  "mqtt_instance_placeholder": "my_printer"
}
```

`POST /api/plugin/temp_eta` with `{"command": ...}`:

| Command                   | Result                                                                   |
| ------------------------- | ------------------------------------------------------------------------ |
| `reset_profile_history`   | Deletes the history files of all profiles: `{"success", "profile_id", "deleted_files"}`. |
| `reset_settings_defaults` | Resets the user-editable settings to their defaults.                     |

Push messages to the browser (`onDataUpdaterPluginMessage`, plugin id `temp_eta`):
`eta_update` per heater, `history_reset` and `settings_reset`.

## Testing

`tests/test_calculator.py` covers the estimators, among others with heat-ups recorded on real
printers, `tests/test_countdown.py` what is made of them for the display,
`tests/test_mqtt_publisher.py` and `tests/test_mqttcore.py` the MQTT path, and
`tests/test_print_temp_eta.py` the plugin behaviour.

## Translations

English and German are included; the interface follows OctoPrint's language setting.

- Templates mark text with `{{ _("…") }}`, the JavaScript with `gettext()`. Sentences with
  values use placeholders, `_.sprintf(gettext("… %(name)s …"), {name: …})`, never concatenated
  pieces. In templates a literal `%` is written `%%`.
- `gettext` only exists once OctoPrint has started: call it inside functions or getters, never
  while a script loads.
- The view model wraps gettext as `_gettext`/`_ngettext` and the MQTT module receives it as
  `t()`; `babel.cfg` lists both as keywords. An `en` catalog exists as well.
- Strings OctoPrint itself translates (Save, Cancel, …) take OctoPrint's German wording. All
  catalogs are merged at runtime, so a different translation would also change OctoPrint's own
  interface.
- The catalogs are `translations/messages.pot` and
  `translations/<locale>/LC_MESSAGES/messages.po` with its compiled `.mo`. Both files are copied
  to `octoprint_temp_eta/translations/`: templates read the `.mo`, the JavaScript strings come
  from the `.po`. `translations/README.txt` has the pybabel commands.
- The Translations job of the CI workflow fails when `messages.pot` or a catalog no longer
  matches the sources.

## Releases

The version lives only in `pyproject.toml`. Pushing a tag `vX.Y.Z` that matches it runs
`release.yaml`, which builds wheel, sdist and the plugin zip and creates a draft release;
publish it by hand. Tags with `a`, `b`, `rc` or `dev` become pre-releases.

## Documentation and wiki sync

`docs/` is the source of this wiki: every `docs/*.md` file is a wiki page and the filename is
the page name. The `wiki-sync` workflow copies them to the wiki on every push to the release
or the development branch that touches the docs, the screenshots or the code, and regenerates
the [Code Reference][code-reference] from the docstrings and JSDoc comments,
leaving out the `test/` and `tests/` folders. Edits made directly in the wiki are
overwritten by the next sync; change the file under `docs/` instead, and link another page as
`Page.md`: the sync turns that into a wiki link. `Home`, `_Sidebar` and `_Footer` live only
in the wiki. Preview the generated pages locally with:

```bash
python .github/scripts/build_wiki.py /tmp/wiki-preview
```

[code-reference]: https://github.com/Ajimaru/OctoPrint-TempETA/wiki/Code-Reference
