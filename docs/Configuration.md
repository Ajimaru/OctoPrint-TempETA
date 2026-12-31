<!-- markdownlint-disable MD033 -->

# Configuration

The settings are under **OctoPrint Settings → Temperature ETA**, organised in tabs: General,
Heating ETA, Cool-down ETA, MQTT, Maintenance and Info. Numeric fields are checked when you save;
saving is blocked until invalid values are fixed.

<img src="../assets/img/settings.png" width="640" alt="Temperature ETA settings, General tab">

## General

| Setting                    | Key                               | Default     | Description                                                                 |
| -------------------------- | --------------------------------- | ----------- | --------------------------------------------------------------------------- |
| Enable Temperature ETA     | `enabled`                         | on          | Master switch; also switches the MQTT tab.                                  |
| Hide ETA while printing    | `suppress_while_printing`         | off         | Show ETAs only while no print job is active.                                |
| Show in sidebar            | `show_in_sidebar`                 | on          | Sidebar panel with one row per heater.                                      |
| Show in navbar             | `show_in_navbar`                  | on          | Compact countdown in the navbar.                                            |
| Show in tab                | `show_in_tab`                     | on          | Dedicated tab with countdowns and history graphs.                           |
| Show progress bars         | `show_progress_bars`              | on          | Progress from the start temperature to the target.                          |
| Show historical graph      | `show_historical_graph`           | on          | History graph per heater in the tab.                                        |
| Historical graph window    | `historical_graph_window_seconds` | `180` s     | Time span the graph shows.                                                  |
| Temperature display        | `temp_display`                    | `octoprint` | °C or °F: follow OctoPrint or override it.                                  |
| Color mode                 | `color_mode`                      | `bands`     | Colour the countdown by remaining time, or fixed colours per state.         |
| Heating / cooling / idle color | `color_heating`, `color_cooling`, `color_idle` | `#5cb85c`, `#337ab7`, `#777777` | Fixed state colours. |
| Update interval            | `update_interval`                 | `1.0` s     | How often ETAs are recalculated and sent to the browser.                    |
| Temperature history size   | `history_size`                    | `60`        | Samples kept per heater for the calculation; a long heat-up is thinned out. |
| Debug logging              | `debug_logging`                   | off         | Throttled diagnostic output in `octoprint.log`.                             |

### Sound alerts and notifications

| Setting                         | Key                                                        | Default  | Description                                       |
| ------------------------------- | ---------------------------------------------------------- | -------- | ------------------------------------------------- |
| Enable sound alerts             | `sound_enabled`                                            | off      | Master switch for sounds.                         |
| Sound: target reached / cool-down done | `sound_target_reached`, `sound_cooldown_finished`   | off      | Which events play a sound.                        |
| Sound volume                    | `sound_volume`                                             | `0.5`    | 0 to 1; the settings have a test button.          |
| Sound min interval              | `sound_min_interval_s`                                     | `10` s   | Rate limit between sounds.                        |
| Enable notifications            | `notification_enabled`                                     | off      | Small toasts in the top right corner.             |
| Notify: target reached / cool-down done | `notification_target_reached`, `notification_cooldown_finished` | off | Which events show a toast.          |
| Notification timeout            | `notification_timeout_s`                                   | `6` s    | How long a toast stays.                           |
| Notification min interval       | `notification_min_interval_s`                              | `10` s   | Rate limit between toasts.                        |

## Heating ETA

| Setting               | Key                  | Default       | Description                                                                 |
| --------------------- | -------------------- | ------------- | --------------------------------------------------------------------------- |
| Enable heating ETA    | `enable_heating_eta` | on            | Calculate and show heating ETAs.                                            |
| Heating threshold     | `threshold_start`    | `5.0`         | A countdown starts when the heater is at least this far below its target.   |
| Threshold unit        | `threshold_unit`     | `octoprint`   | Unit of the threshold: follow OctoPrint, °C or °F.                          |
| Calculation algorithm | `algorithm`          | `exponential` | `exponential` (tracks the slow-down near the target) or `linear`.           |

The algorithms are explained on the [Algorithms](Algorithms.md) page.

## Cool-down ETA

| Setting               | Key                                                              | Default            | Description                                                         |
| --------------------- | ---------------------------------------------------------------- | ------------------ | ------------------------------------------------------------------- |
| Enable cool-down ETA  | `enable_cooldown_eta`                                            | on                 | Calculate an ETA after a heater's target is set to 0.               |
| Mode                  | `cooldown_mode`                                                  | `threshold`        | `threshold`: until a fixed temperature; `ambient`: until near room temperature. |
| Cool-down targets     | `cooldown_target_tool0`, `cooldown_target_bed`, `cooldown_target_chamber` | 50, 40, 30 °C | Per-heater goal in threshold mode.                          |
| Ambient temperature   | `cooldown_ambient_temp`                                          | empty              | Fixed ambient value for ambient mode; empty = learned from the lowest reading. |
| Hysteresis            | `cooldown_hysteresis_c`                                          | `1.0` °C           | How close to the goal the cool-down counts as finished.             |
| Fit window            | `cooldown_fit_window_seconds`                                    | `120` s            | How much recent data the cool-down fit uses; in threshold mode more while the temperature falls slowly. |

## MQTT

Publishing ETAs and state changes over MQTT (through the OctoPrint-MQTT plugin) is described
on the [MQTT](MQTT.md) page.

## Maintenance

- **Reset profile history** deletes the persisted ETA history files of all printer profiles
  in the plugin's data folder.
- **Restore defaults** resets this plugin's settings; history files stay.

## Info

Links to this wiki, and a short explanation of how the ETAs are calculated with an FAQ.

## Advanced keys

These keys are not in the dialog and rarely need changing; set them in `config.yaml` under
`plugins.temp_eta`:

| Key                         | Default      | Description                                                          |
| --------------------------- | ------------ | -------------------------------------------------------------------- |
| `persist_backoff_initial_s` | `60`         | First history write after a heat-up starts.                          |
| `persist_backoff_max_s`     | `300`        | Longest interval between history writes (the interval doubles).      |
| `persist_backoff_reset_s`   | `30`         | Quiet time after which the write schedule starts over.               |
| `persist_max_json_bytes`    | `262144`     | Size cap of a history file; the oldest samples are trimmed first.    |

Next: the [User Guide](User-Guide.md) shows the displays and explains the countdowns.
