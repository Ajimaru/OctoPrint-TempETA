<!-- markdownlint-disable MD041 MD033-->
<p align="center">
  <img src="octoprint_temp_eta/static/img/temp_eta.svg" alt="Temperature ETA Logo" width="96" />
</p>
<h1 align="center">OctoPrint Temperature ETA Plugin</h1>
<!-- markdownlint-enable MD041 MD033-->

[![License](https://img.shields.io/github/license/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=gnu&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA#license)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![OctoPrint](https://img.shields.io/badge/OctoPrint-1.10.2%2B-blue.svg?style=flat-square&logo=octoprint&logoColor=white)](https://octoprint.org)
[![Latest Release](https://img.shields.io/github/v/release/Ajimaru/OctoPrint-TempETA?sort=semver&style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/releases/latest)
![Downloads](https://img.shields.io/github/downloads/Ajimaru/OctoPrint-TempETA/total.svg?style=flat-square&logo=github&logoColor=white)
[![Made with Love](https://img.shields.io/badge/made_with-❤️-ff69b4?style=flat-square)](https://github.com/Ajimaru/OctoPrint-TempETA)

### Heat Up and Cool Down with Confidence

[![35% Vibe_Coded](https://img.shields.io/badge/35%25-Vibe_Coded-ff69b4?style=flat-square&logo=githubcopilot&logoColor=white)](https://github.com/ai-ecoverse/vibe-coded-badge-action)

> [!NOTE]
> **About this project.** I built this for my own printer setup with AI, and if
> it helps others, even better. I have tested it to the best of my knowledge and
> ability, and every change is backed by an automated test suite, CI, and
> security scans (Bandit, CodeQL). Disclosed here per the OctoPrint plugin guidelines.
> Issues and PRs are welcome.

<!-- markdownlint-disable MD033-->
<strong>
  Display real-time countdown/ETA when your 3D printer's bed, hotend, or chamber is heating up or cooling down.<br />
  No more guessing how long until your print starts or is ready for maintenance!
</strong>

#### Heating

<img src="assets/img/Temperature_ETA_heating.png" alt="Heating ETA" width="666" />

#### Cooling

<img src="assets/img/Temperature_ETA_cooling.png" alt="Cooling ETA" width="666" />
<!-- markdownlint-enable MD033-->

## Table of Contents

<!-- markdownlint-disable MD033 -->
<details>

- [Table of Contents](#table-of-contents)
- [Features](#features)
- [Installation](#installation)
  - [Via Plugin Manager (Recommended)](#via-plugin-manager-recommended)
  - [Manual Installation](#manual-installation)
- [Configuration](#configuration)
  - [General](#general)
  - [Heating ETA](#heating-eta)
  - [Cool-down ETA](#cool-down-eta)
  - [MQTT](#mqtt)
  - [Maintenance](#maintenance)
  - [Help](#help)
  - [Settings Defaults](#settings-defaults)
- [How It Works](#how-it-works)
- [MQTT Message Format](#mqtt-message-format)
- [FAQ](#faq)
- [Contributing](#contributing)
- [License](#license)
- [Support](#support)
- [Credits](#credits)
- [100% Badge Coverage](#100-badge-coverage)

</details>
<!-- markdownlint-enable MD033 -->

## Features

- ⏱️ **Real-time ETA countdown** for bed, hotend and chamber heating or cooling
- 🌡️ **Smart calculation algorithms**: Exponential (default) and linear models
- 📊 **Flexible display**: Show ETA in navbar, sidebar, and/or a dedicated tab
- 📈 **Progress bars**: Show progress to target in the sidebar and tab views
- 📉 **Historical temperature graphs**: A dedicated history view in the tab with a configurable time window
- ⏳ **Heating ETA**: Estimates time remaining until target temperature is reached
- 🧊 **Cool-down ETA**: Estimates time remaining until cool-down target is reached (target set to 0), with two modes: threshold-based and ambient-based
- 🎛️ **Configurable thresholds**: Start countdown when within a configurable delta to target
- 🎨 **Status colors**: Optional color bands for heating/cooling/idle states
- 🔔 **Sound alerts**: Play a sound when target is reached or cool-down finishes
- 🖥️ **Browser toast notifications**: Small top-right notifications for key events (default off)
- 📡 **MQTT integration**: Publish ETA data and state changes via the [OctoPrint-MQTT plugin](https://plugins.octoprint.org/plugins/mqtt/), with optional Home Assistant autodiscovery
- 🔁 **Reset history**: One-click reset deletes persisted history files for all printer profiles
- 🧰 **Multiple heaters**: Supports tools, bed and chamber (as reported by OctoPrint/printer)
- 🌍 **Internationalization**: English and German included, easily extensible
- 🧮 **Supports °C and °F** based on OctoPrint settings
- ⚙️ **Highly configurable**: Many settings to tailor behavior and display to your needs
- 🚀 **Lightweight**: Minimal performance impact (~2Hz monitoring)

## Installation

### Via Plugin Manager (Recommended)

1. Open OctoPrint web interface
2. Navigate to **Settings** → **Plugin Manager**
3. Click **Get More...**
4. Click **Install from URL** and enter:
   `https://github.com/Ajimaru/OctoPrint-TempETA/releases/latest/download/octoprint_tempeta-latest.zip`
5. Click **Install**
6. Restart OctoPrint

### Manual Installation

<!-- markdownlint-disable MD033 -->
<details>
<summary>Manual pip install (advanced users)</summary>

```bash
pip install https://github.com/Ajimaru/OctoPrint-TempETA/releases/latest/download/octoprint_tempeta-latest.zip
```

The `releases/latest` URL always points to the newest stable release.

</details>
<!-- markdownlint-enable MD033 -->

## Configuration

Configure the plugin in **Settings** → **Temperature ETA**:

<!-- markdownlint-disable MD033 -->

<img
  src="assets/img/Temperature_ETA_settings.png"
  alt="Temperature ETA settings"
  width="666"
/>

<!-- markdownlint-enable MD033 -->

The settings UI is organized into multiple tabs:

### General

<!-- markdownlint-disable MD033 -->
<details>
<summary><strong>General Settings</strong> (click to expand)</summary>

- **Enable Temperature ETA**: Master switch for the plugin
- **Hide ETA while printing**: Optionally suppress ETA during active print jobs
- **Show in sidebar / navbar / tab**: Independently enable the UI placements
- **Show progress bars**: Show progress bars in sidebar and tab
- **Show historical graph** + **Historical graph window (seconds)**: Configure the history graph in the tab
- **Temperature display**: Use OctoPrint's preference or override it
- **Status colors**: Configure time-based bands or fixed status colors (heating/cooling/idle)
- **Update & Logging**:
  - **Update interval** + **Temperature history size**: Control refresh rate and retained samples
  - **Debug logging** (optional): Enables additional log output (may be noisy)
- **Sound alerts** (optional): Enable per-event sounds, volume, rate limit, and a test button
- **Browser notifications** (optional): Enable per-event toasts, timeout, and rate limit

Note: Numeric settings inputs are validated (min/max/range) and saving is blocked until invalid values are fixed.

</details>
<!-- markdownlint-enable MD033 -->

## How It Works

1. **Temperature Monitoring**: Plugin registers for temperature callbacks (~2Hz frequency)
2. **Rate Calculation**: Analyzes temperature history to determine heating rate (°C/second)
3. **ETA Estimation**: Uses selected algorithm (linear/exponential) to predict time to target
4. **Display Update**: Sends countdown to frontend via WebSocket (1Hz default)
5. **Smart Thresholds**: Only shows ETA when heating or cooling and within configured threshold

### Heating ETA

<!-- markdownlint-disable MD033 -->
<details>
<summary><strong>Heating ETA Settings</strong> (click to expand)</summary>

- **Enable heating ETA**: Controls whether heating ETAs are shown/calculated
- **Heating threshold** + **Threshold unit**: Start ETA when within a configured delta to the target
- **Calculation algorithm**: Exponential (default) or linear

</details>
<!-- markdownlint-enable MD033 -->

### Cool-down ETA

<!-- markdownlint-disable MD033 -->
<details>
<summary><strong>Cool-down ETA Settings</strong> (click to expand)</summary>

- **Enable cool-down ETA**: Turn cool-down ETA on/off
- **Mode**:
  - **Threshold target (default)**: Estimate time until a fixed, per-heater target is reached
  - **Ambient-based target**: Estimate time until near ambient temperature (best-effort)
- **Cool-down targets**: Configure per-heater targets (tool0/bed/chamber) for threshold mode
- **Ambient temperature** (optional): Provide a fixed ambient value for ambient mode
- **Hysteresis / fit window**: Controls when cool-down ETA disappears and how much recent data is used

</details>
<!-- markdownlint-enable MD033 -->

### MQTT

<!-- markdownlint-disable MD033 -->
<details>
<summary><strong>MQTT Settings</strong> (click to expand)</summary>

> **Requires the [OctoPrint-MQTT plugin](https://plugins.octoprint.org/plugins/mqtt/).** All MQTT publishing is delegated to it; the broker connection (host, port, credentials, TLS) is configured there. Older TempETA broker settings are removed automatically on upgrade. Home Assistant must use the same broker, directly or through a bridge.

The MQTT tab looks and works the same in TempETA, SpoolManagerExtended and MaintenanceManagerProPlus. A status line at the top shows whether OctoPrint-MQTT is installed, whether the broker takes the messages and how many entities Home Assistant got. The tab follows the plugin's own on/off switch (General).

- **Publish via MQTT**: Master switch for MQTT publishing via the OctoPrint-MQTT plugin
- **Base topic**: Root MQTT topic (default: `octoprint/temp_eta`)
- **Append the instance name** (default: on) and **Instance name**: the instance name is set from Settings › Appearance › Title on the first start, the host name without one; it must be unique on the broker. It goes into the topics in lower case with `_` for spaces and other characters (`My Printer` → `my_printer`). An upgrade keeps what the topics carried before: the appearance title, the custom identifier, or nothing.
  - **Active topics** lists the topics live, e.g. `octoprint/temp_eta/my_printer/bed/eta`
  - ETA updates are published to: `{active_topic}/{heater}/eta`
  - State changes are published to: `{active_topic}/{heater}/state_change`
  - `{active_topic}/status` is `online` while OctoPrint runs and `offline` after it stopped (always retained)
- **QoS**: MQTT Quality of Service level (0=At most once, 1=At least once, 2=Exactly once)
- **Retain state messages**: Enable MQTT retain flag (new subscribers receive the last message)
- **Minimum interval**: Minimum seconds between MQTT publishes, tracked per heater (default: `1.0`)
- **Announce as a Home Assistant device**: Publish retained discovery configs so the per-heater ETA sensors appear automatically as the device _TempETA (instance)_ in Home Assistant. They are announced again when Home Assistant or the broker restarts (the last ETA of every heater goes out again as well), heaters the printer profile no longer has are removed, and the sensors are unavailable while OctoPrint is stopped. After a crash or a power cut they stay available until OctoPrint is back.
- **Discovery prefix**: Home Assistant discovery topic prefix (default: `homeassistant`)

Note: messages are not queued while the OctoPrint-MQTT plugin is disconnected from the broker — stale ETA values would mislead consumers, so they are dropped instead.

</details>
<!-- markdownlint-enable MD033 -->

### Maintenance

<!-- markdownlint-disable MD033 -->
<details>
<summary><strong>Maintenance Actions</strong> (click to expand)</summary>

- **Reset profile history**: Deletes all persisted ETA history JSON files for all printer profiles (stored in OctoPrint's plugin data folder)
- **Restore defaults**: Resets only this plugin's settings back to defaults (does not delete history files)

</details>
<!-- markdownlint-enable MD033 -->

### Help

<!-- markdownlint-disable MD033 -->
<details>
<summary><strong>How is ETA calculated?</strong> (click to expand)</summary>

**ETA Logic Overview**
The plugin estimates how long it will take for each heater (bed, hotend, chamber) to reach its target temperature (heating) or cool down to a set value (cooling). It does this by analyzing recent temperature history and applying a calculation algorithm.

#### Algorithms Used

- **Exponential ETA (default):**
  Models the heater's approach to its target as an exponential curve, fitting the
  steady-state temperature the heater is actually heading for rather than assuming
  it is the target itself. This tracks the slow-down near the target, which matters
  most for heated beds.

- **Linear ETA:**
  Fits the rate of temperature change (°C/s) by least-squares regression over the
  last 10 seconds of data. ETA is the remaining temperature difference divided by
  this rate. Simpler and fast, but while a heater's rate tapers off it can hold a
  stale estimate instead of counting down.

#### Key Points

- ETA is only shown when the heater is actively heating/cooling and within a configurable threshold of the target.
- The plugin automatically handles multiple heaters and adapts to target changes.
- Calculations piggyback on OctoPrint's existing ~2Hz temperature updates and are lightweight pure Python (no numpy/scipy) — a few hundred floating-point operations per heater.

</details>
<!-- markdownlint-enable MD033 -->

### Settings Defaults

<!-- markdownlint-disable MD033 MD040 -->
<details>
<summary><strong>Default Plugin Settings</strong> (click to expand)</summary>

The following defaults apply to the user-editable plugin settings:

<table>
<thead>
<tr>
<th>Setting</th>
<th>Key</th>
<th>Default</th>
</tr>
</thead>
<tbody>
<tr><td>Enable Temperature ETA</td><td><code>enabled</code></td><td><code>true</code></td></tr>
<tr><td>Enable heating ETA</td><td><code>enable_heating_eta</code></td><td><code>true</code></td></tr>
<tr><td>Hide ETA while printing</td><td><code>suppress_while_printing</code></td><td><code>false</code></td></tr>
<tr><td>Show in sidebar</td><td><code>show_in_sidebar</code></td><td><code>true</code></td></tr>
<tr><td>Show in navbar</td><td><code>show_in_navbar</code></td><td><code>true</code></td></tr>
<tr><td>Show in tab</td><td><code>show_in_tab</code></td><td><code>true</code></td></tr>
<tr><td>Show progress bars</td><td><code>show_progress_bars</code></td><td><code>true</code></td></tr>
<tr><td>Show historical graph</td><td><code>show_historical_graph</code></td><td><code>true</code></td></tr>
<tr><td>Graph window (seconds)</td><td><code>historical_graph_window_seconds</code></td><td><code>180</code></td></tr>
<tr><td>Temperature display</td><td><code>temp_display</code></td><td><code>octoprint</code></td></tr>
<tr><td>Heating threshold</td><td><code>threshold_start</code></td><td><code>5.0 °C</code></td></tr>
<tr><td>Threshold unit</td><td><code>threshold_unit</code></td><td><code>octoprint</code></td></tr>
<tr><td>Algorithm</td><td><code>algorithm</code></td><td><code>exponential</code></td></tr>
<tr><td>Update Interval</td><td><code>update_interval</code></td><td><code>1.0 s</code></td></tr>
<tr><td>History Size</td><td><code>history_size</code></td><td><code>60</code></td></tr>
<tr><td>Enable cool-down ETA</td><td><code>enable_cooldown_eta</code></td><td><code>true</code></td></tr>
<tr><td>Cool-down mode</td><td><code>cooldown_mode</code></td><td><code>threshold</code></td></tr>
<tr><td>Enable debug logging</td><td><code>debug_logging</code></td><td><code>false</code></td></tr>
<tr><td>Color mode</td><td><code>color_mode</code></td><td><code>bands</code></td></tr>
<tr><td>Heating color</td><td><code>color_heating</code></td><td><code>#5cb85c</code></td></tr>
<tr><td>Cooling color</td><td><code>color_cooling</code></td><td><code>#337ab7</code></td></tr>
<tr><td>Idle color</td><td><code>color_idle</code></td><td><code>#777777</code></td></tr>
<tr><td>Enable sound alerts</td><td><code>sound_enabled</code></td><td><code>false</code></td></tr>
<tr><td>Sound: target reached</td><td><code>sound_target_reached</code></td><td><code>false</code></td></tr>
<tr><td>Sound: cool-down done</td><td><code>sound_cooldown_finished</code></td><td><code>false</code></td></tr>
<tr><td>Sound volume</td><td><code>sound_volume</code></td><td><code>0.5</code></td></tr>
<tr><td>Sound min interval</td><td><code>sound_min_interval_s</code></td><td><code>10.0 s</code></td></tr>
<tr><td>Enable notifications</td><td><code>notification_enabled</code></td><td><code>false</code></td></tr>
<tr><td>Notify: target reached</td><td><code>notification_target_reached</code></td><td><code>false</code></td></tr>
<tr><td>Notify: cool-down done</td><td><code>notification_cooldown_finished</code></td><td><code>false</code></td></tr>
<tr><td>Notification timeout</td><td><code>notification_timeout_s</code></td><td><code>6.0 s</code></td></tr>
<tr><td>Notification min interval</td><td><code>notification_min_interval_s</code></td><td><code>10.0 s</code></td></tr>
<tr><td>Enable MQTT</td><td><code>mqtt_enabled</code></td><td><code>false</code></td></tr>
<tr><td>MQTT base topic</td><td><code>mqtt_base_topic</code></td><td><code>octoprint/temp_eta</code></td></tr>
<tr><td>MQTT append instance name</td><td><code>mqtt_append_instance</code></td><td><code>true</code></td></tr>
<tr><td>MQTT instance name</td><td><code>mqtt_instance_name</code></td><td>set on the first start</td></tr>
<tr><td>MQTT QoS</td><td><code>mqtt_qos</code></td><td><code>0</code></td></tr>
<tr><td>MQTT retain</td><td><code>mqtt_retain</code></td><td><code>false</code></td></tr>
<tr><td>MQTT publish interval</td><td><code>mqtt_publish_interval</code></td><td><code>1.0 s</code></td></tr>
<tr><td>MQTT HA autodiscovery</td><td><code>mqtt_discovery_enabled</code></td><td><code>false</code></td></tr>
<tr><td>MQTT HA discovery prefix</td><td><code>mqtt_discovery_prefix</code></td><td><code>homeassistant</code></td></tr>
</tbody>
</table>

</details>
<!-- markdownlint-enable MD033 MD040 -->

## MQTT Message Format

<!-- markdownlint-disable MD033 -->
<details>
<summary><strong>MQTT Message Format Details</strong> (click to expand)</summary>

**ETA Updates** (`{active_topic}/{heater}/eta`):

```json
{
  "heater": "bed",
  "eta_seconds": 120.5,
  "eta_kind": "heating",
  "target": 60.0,
  "actual": 40.2,
  "cooldown_target": null,
  "timestamp": 1234567890.123,
  "state": "heating"
}
```

**State Changes** (`{active_topic}/{heater}/state_change`):

Where `active_topic` is `{base_topic}/{instance}` (the instance name as above), or `{base_topic}` with **Append the instance name** off.

```json
{
  "heater": "bed",
  "state": "at_target",
  "previous_state": "heating",
  "timestamp": 1234567890.456,
  "actual": 60.0,
  "target": 60.0
}
```

</details>
<!-- markdownlint-enable MD033 -->

## FAQ

**Q: Why does the ETA jump around?**
A: Temperature changes aren't perfectly linear. The plugin uses recent data to calculate rate. Longer threshold values provide more stable estimates.

**Q: Can I use this with multiple hotends?**
A: Yes. The UI registers heaters dynamically as OctoPrint reports them (e.g. tool0, tool1, ...).

**Q: Does this work with chamber heaters?**
A: Yes! Enable chamber in settings if your printer has a chamber heater.

**Q: Will this slow down my prints?**
A: No. The plugin piggybacks on the temperature updates OctoPrint already receives (~2Hz) and the math is trivial. Impact is negligible.

**Q: Can I hide the ETA during an active print?**
A: Yes. If you enable "Hide ETA while printing", the plugin will only show ETA when no print job is active. If the option is disabled (default), ETA is shown whenever the target temperature is at least the configured heating threshold above the current temperature.

## Contributing

Contributions welcome! Please:

1. Fork the repository
2. Create a feature branch: `git checkout -b wip/my-feature`
3. Write tests for new features
4. Submit a pull request
5. For local development scripts (setup, restart helper, post-commit build hook, performance monitor), see [.development/README.md](.development/README.md).
6. See [CONTRIBUTING.md](CONTRIBUTING.md) for detailed guidelines.
7. Please follow our [Code of Conduct](CODE_OF_CONDUCT.md).

Note: `main` is protected on GitHub, so changes go through PRs.

## License

AGPLv3 - See [LICENSE](LICENSE) for details.

## Support

- 🐛 **Bug Reports**: [GitHub Issues](https://github.com/Ajimaru/OctoPrint-TempETA/issues)
- 💬 **Discussion**: [Github Discussions](https://github.com/Ajimaru/OctoPrint-TempETA/discussions)

Note: For logs and troubleshooting, enable "debug logging" in the plugin settings.

## Credits

- **Original Request**: [Issue #469](https://github.com/OctoPrint/OctoPrint/issues/469) by [@CptanPanic](https://github.com/CptanPanic) (2014)
- **Development**: Built following [OctoPrint Plugin Guidelines](https://docs.octoprint.org/en/main/plugins/index.html)
- **Contributors**: See [AUTHORS.md](AUTHORS.md)

## 100% Badge Coverage

Summary: this project exposes many status and quality badges (CI, linting, coverage, releases, maintenance, etc.). The full badge set is available below; click to expand for details.

<!-- markdownlint-disable MD033 -->
<details>
<summary>Show all badges</summary>

### 🏗️ 1. Build & Test Status

![Build Status](https://img.shields.io/github/actions/workflow/status/Ajimaru/OctoPrint-TempETA/ci.yml?style=flat-square&logo=githubactions&logoColor=white)
[![CI](https://github.com/Ajimaru/OctoPrint-TempETA/actions/workflows/ci.yml/badge.svg?branch=main&style=flat-square)](https://github.com/Ajimaru/OctoPrint-TempETA/actions/workflows/ci.yml?query=branch%3Amain)
[![i18n](https://github.com/Ajimaru/OctoPrint-TempETA/actions/workflows/i18n.yml/badge.svg?branch=main&style=flat-square)](https://github.com/Ajimaru/OctoPrint-TempETA/actions/workflows/i18n.yml?query=branch%3Amain)
[![Docs](https://github.com/Ajimaru/OctoPrint-TempETA/actions/workflows/docs.yml/badge.svg?branch=main&style=flat-square)](https://github.com/Ajimaru/OctoPrint-TempETA/actions/workflows/docs.yml?query=branch%3Amain)

### 🧪 2. Code Quality & Formatting

[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg?style=flat-square&logo=black&logoColor=white)](https://github.com/psf/black)
[![Imports: isort](https://img.shields.io/badge/%20imports-isort-%231674b1?style=flat-square&labelColor=ef8336&logo=python&logoColor=white)](https://pycqa.github.io/isort/)
[![Code style: prettier](https://img.shields.io/badge/code_style-prettier-ff69b4.svg?style=flat-square&logo=prettier&logoColor=white)](https://github.com/prettier/prettier)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit&logoColor=white&style=flat-square)](https://pre-commit.com/)
[![Codacy Badge](https://app.codacy.com/project/badge/Grade/e56b3886f23743409c046051b20b6d9a)](https://app.codacy.com/gh/Ajimaru/OctoPrint-TempETA/dashboard?utm_source=gh&utm_medium=referral&utm_content=&utm_campaign=Badge_grade)
[![Coverage](https://codecov.io/gh/Ajimaru/OctoPrint-TempETA/graph/badge.svg?branch=main)](https://codecov.io/gh/Ajimaru/OctoPrint-TempETA)
[![Pylint Score](https://img.shields.io/badge/pylint-10.0-green.svg?style=flat-square&logo=python&logoColor=white)](https://www.pylint.org/)
[![Bandit Security](https://img.shields.io/badge/bandit-security-green.svg?style=flat-square&logo=python&logoColor=white)](https://bandit.readthedocs.io/en/latest/)
[![Depfu](https://badges.depfu.com/badges/fabdcaaffaf7e338fb2c356be20c6ead/status.svg)](https://depfu.com)
[![Depfu](https://badges.depfu.com/badges/fabdcaaffaf7e338fb2c356be20c6ead/count.svg)](https://depfu.com/github/Ajimaru/OctoPrint-TempETA?project_id=70413)
[![Known Vulnerabilities](https://snyk.io/test/github/Ajimaru/OctoPrint-TempETA/badge.svg)](https://snyk.io/test/github/Ajimaru/OctoPrint-TempETA)

### 🔄 3. CI/CD & Release

[![SemVer](https://img.shields.io/badge/semver-2.0.0-blue?style=flat-square&logo=semver&logoColor=white)](https://semver.org/)
[![Release Date](https://img.shields.io/github/release-date/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/releases)
[![Latest Release](https://img.shields.io/github/v/release/Ajimaru/OctoPrint-TempETA?sort=semver&style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/releases/latest)
![Downloads](https://img.shields.io/github/downloads/Ajimaru/OctoPrint-TempETA/total.svg?style=flat-square&logo=github&logoColor=white)
[![Pre‑Release](https://img.shields.io/github/v/release/Ajimaru/OctoPrint-TempETA?include_prereleases&label=pre-release&style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/releases)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![OctoPrint](https://img.shields.io/badge/OctoPrint-1.10.2%2B-blue.svg?style=flat-square&logo=octoprint&logoColor=white)](https://octoprint.org)
[![Maintenance](https://img.shields.io/maintenance/yes/2026?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/graphs/commit-activity)

### 📊 4. Repository Activity

[![Open Issues](https://img.shields.io/github/issues/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/issues?q=is%3Aissue%20state%3Aopen)
[![Closed Issues](https://img.shields.io/github/issues-closed-raw/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/issues?q=is%3Aissue%20state%3Aclosed)
[![Open PRs](https://img.shields.io/github/issues-pr/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/pulls?q=is%3Apr+is%3Aopen)
[![Closed PRs](https://img.shields.io/github/issues-pr-closed/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/pulls?q=is%3Apr+is%3Aclosed)
[![Last Commit](https://img.shields.io/github/last-commit/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/commits/main)
[![Commit Activity (year)](https://img.shields.io/github/commit-activity/y/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/graphs/commit-activity)
[![Contributors](https://img.shields.io/github/contributors/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/graphs/contributors)

### 🧾 5. Metadata

![Code Size](https://img.shields.io/github/languages/code-size/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)
[![Security](https://img.shields.io/badge/security-policy-blue?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/blob/main/SECURITY.md)
[![Snyk](https://img.shields.io/badge/security-snyk-blueviolet?style=flat-square&logo=snyk&logoColor=white)](https://app.snyk.io)
![Languages Count](https://img.shields.io/github/languages/count/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)
![Top Language](https://img.shields.io/github/languages/top/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)
[![License](https://img.shields.io/github/license/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=gnu&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA#license)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/pulls)

</details>
<!-- markdownlint-enable MD033 -->

---

![Stars](https://img.shields.io/github/stars/Ajimaru/OctoPrint-TempETA?style=social&logo=github)
![Forks](https://img.shields.io/github/forks/Ajimaru/OctoPrint-TempETA?style=social&logo=github)
![Watchers](https://img.shields.io/github/watchers/Ajimaru/OctoPrint-TempETA?style=social&logo=github)

**Like this plugin?** ⭐ Star the repo and share it with the OctoPrint community!
