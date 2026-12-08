<!-- markdownlint-disable MD033 MD041 -->
<p align="center">
  <img src="octoprint_temp_eta/static/img/temp_eta.svg" alt="OctoPrint‑TempETA icon" width="96" />
</p>
<h1 align="center">OctoPrint‑TempETA</h1>
<!-- markdownlint-enable MD033 MD041 -->

[![License](https://img.shields.io/github/license/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=gnu&logoColor=white)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9--3.15-blue?style=flat-square&logo=python&logoColor=white)](https://www.python.org)
[![OctoPrint](https://img.shields.io/badge/OctoPrint-1.10.2%2B-blue?style=flat-square&logo=octoprint&logoColor=white)](https://octoprint.org)
[![Release](https://img.shields.io/github/v/release/Ajimaru/OctoPrint-TempETA?sort=semver&style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/releases/latest)
[![Pre-release](https://img.shields.io/github/v/release/Ajimaru/OctoPrint-TempETA?include_prereleases&sort=semver&label=pre-release&style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/releases)
[![Downloads](https://img.shields.io/github/downloads/Ajimaru/OctoPrint-TempETA/total?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/releases)
[![Made with Love](https://img.shields.io/badge/made_with-%E2%9D%A4%EF%B8%8F-ff69b4?style=flat-square)](https://github.com/Ajimaru/OctoPrint-TempETA)

**Shows a live countdown until your bed, hotend or chamber reaches its target temperature.**\
**After printing it counts down until everything has cooled down again.**

<!-- markdownlint-disable MD033 -->
<p align="center">
  <img src="assets/img/heating.png" width="440" alt="Tab with a heating countdown for the hotend">
  <br>
  <em>Real-time countdown – time left until the hotend reaches its target</em>
</p>

<br>

<p align="center">
  <img src="assets/img/sidebar.png" width="300" alt="Sidebar with countdowns and progress bars for tool and bed">
  <br>
  <em>Sidebar – every heater with countdown, temperatures and progress</em>
</p>

<!-- markdownlint-enable MD033 -->

## Highlights

- ⏱️ **Live countdown** – for every tool, the bed and the chamber
- 🧊 **Cool-down ETA** – until a safe temperature or close to room temperature
- 🧮 **Two algorithms** – exponential (tracks the slow-down near the target) or linear
- 📊 **Navbar, sidebar and tab** – with progress bars and a temperature history graph
- 🔔 **Alerts** – optional sounds and toasts when a target is reached
- 📡 **MQTT and Home Assistant** – via the OctoPrint-MQTT plugin, with auto-discovery

## About this project

> [!NOTE]
> I built this plugin for my own printer setup with the help
> of AI, and if it helps others, even better. I have tested it to the best of my
> knowledge and ability; every change runs through an automated test suite, CI and security
> scanning (CodeQL, secret scanning). Disclosed here per the OctoPrint plugin
> guidelines. Issues and discussions are welcome.

## Installation

In OctoPrint, open **Settings → Plugin Manager → Get More…**, paste this URL
under **… from URL**, click **Install** and restart OctoPrint:

```text
https://github.com/Ajimaru/OctoPrint-TempETA/releases/latest/download/OctoPrint-TempETA-latest.zip
```

The link always installs the newest stable release; updates then arrive through
OctoPrint's Software Update. Pre-releases and older versions are on the
[releases page](https://github.com/Ajimaru/OctoPrint-TempETA/releases).

## Documentation

Configuration, usage and development notes live in the **[wiki](https://github.com/Ajimaru/OctoPrint-TempETA/wiki)**:

- [Configuration](https://github.com/Ajimaru/OctoPrint-TempETA/wiki/Configuration) – every setting, cool-down modes and advanced keys
- [User Guide](https://github.com/Ajimaru/OctoPrint-TempETA/wiki/User-Guide) – countdowns, history graph, cool-down and FAQ
- [MQTT](https://github.com/Ajimaru/OctoPrint-TempETA/wiki/MQTT) – topics, payloads and Home Assistant discovery
- [Algorithms](https://github.com/Ajimaru/OctoPrint-TempETA/wiki/Algorithms) – how the ETAs are calculated
- [Development Guide](https://github.com/Ajimaru/OctoPrint-TempETA/wiki/Development-Guide) – architecture, data flow, API and code reference

## Code of Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md).

## License

AGPL-3.0-or-later – see [LICENSE](LICENSE).

## Support

- 🐛 [Issues](https://github.com/Ajimaru/OctoPrint-TempETA/issues) – bug reports and feature requests
- 💬 [Discussions](https://github.com/Ajimaru/OctoPrint-TempETA/discussions) – questions, ideas and show-and-tell

## 100% Badge Coverage

Every status and quality badge of this project, grouped by topic.

<!-- markdownlint-disable MD033 -->
<details>
<summary>Show all badges</summary>

### 🏗️ Build & Test

[![CI](https://img.shields.io/github/actions/workflow/status/Ajimaru/OctoPrint-TempETA/ci.yml?branch=main&style=flat-square&label=CI&logo=githubactions&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/actions/workflows/ci.yml?query=branch%3Amain)
[![CodeQL](https://img.shields.io/github/actions/workflow/status/Ajimaru/OctoPrint-TempETA/codeql.yml?branch=main&style=flat-square&label=CodeQL&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/actions/workflows/codeql.yml?query=branch%3Amain)
[![Release](https://img.shields.io/github/actions/workflow/status/Ajimaru/OctoPrint-TempETA/release.yaml?style=flat-square&label=release&logo=githubactions&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/actions/workflows/release.yaml)
[![Wiki sync](https://img.shields.io/github/actions/workflow/status/Ajimaru/OctoPrint-TempETA/wiki-sync.yml?branch=main&style=flat-square&label=wiki&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/actions/workflows/wiki-sync.yml?query=branch%3Amain)

### 🧪 Code Quality

[![Code style: Ruff](https://img.shields.io/badge/code%20style-ruff-261230?style=flat-square&logo=ruff&logoColor=D7FF64)](https://github.com/astral-sh/ruff)
[![Imports: isort](https://img.shields.io/badge/%20imports-isort-%231674b1?style=flat-square&labelColor=ef8336&logo=python&logoColor=white)](https://pycqa.github.io/isort/)
[![Code style: prettier](https://img.shields.io/badge/code_style-prettier-ff69b4?style=flat-square&logo=prettier&logoColor=white)](https://github.com/prettier/prettier)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?style=flat-square&logo=pre-commit&logoColor=white)](https://pre-commit.com/)
[![Codacy](https://img.shields.io/codacy/grade/e56b3886f23743409c046051b20b6d9a/main?style=flat-square&logo=codacy&logoColor=white)](https://app.codacy.com/gh/Ajimaru/OctoPrint-TempETA/dashboard?branch=main)
[![Coverage](https://img.shields.io/codecov/c/github/Ajimaru/OctoPrint-TempETA/main?style=flat-square&logo=codecov&logoColor=white)](https://app.codecov.io/gh/Ajimaru/OctoPrint-TempETA/tree/main)

### 🔄 Release

[![Versioning: PEP 440](https://img.shields.io/badge/versioning-PEP%20440-blue?style=flat-square&logo=python&logoColor=white)](https://peps.python.org/pep-0440/)
[![Release date](https://img.shields.io/github/release-date/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/releases)
[![Maintenance](https://img.shields.io/maintenance/yes/2026?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/graphs/commit-activity)

### 📊 Activity

[![Open issues](https://img.shields.io/github/issues/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/issues?q=is%3Aissue%20state%3Aopen)
[![Closed issues](https://img.shields.io/github/issues-closed-raw/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/issues?q=is%3Aissue%20state%3Aclosed)
[![Open PRs](https://img.shields.io/github/issues-pr/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/pulls?q=is%3Apr%20is%3Aopen)
[![Closed PRs](https://img.shields.io/github/issues-pr-closed/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/pulls?q=is%3Apr%20is%3Aclosed)
[![Last commit](https://img.shields.io/github/last-commit/Ajimaru/OctoPrint-TempETA/main?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/commits/main)
[![Commit activity](https://img.shields.io/github/commit-activity/y/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/graphs/commit-activity)
[![Contributors](https://img.shields.io/github/contributors/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)](https://github.com/Ajimaru/OctoPrint-TempETA/graphs/contributors)

### 🧾 Metadata

![Code size](https://img.shields.io/github/languages/code-size/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)
[![Security policy](https://img.shields.io/badge/security-policy-blue?style=flat-square&logo=github&logoColor=white)](SECURITY.md)
![Languages](https://img.shields.io/github/languages/count/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)
![Top language](https://img.shields.io/github/languages/top/Ajimaru/OctoPrint-TempETA?style=flat-square&logo=github&logoColor=white)

</details>
<!-- markdownlint-enable MD033 -->

---

![Stars](https://img.shields.io/github/stars/Ajimaru/OctoPrint-TempETA?style=social&logo=github)
![Forks](https://img.shields.io/github/forks/Ajimaru/OctoPrint-TempETA?style=social&logo=github)
![Watchers](https://img.shields.io/github/watchers/Ajimaru/OctoPrint-TempETA?style=social&logo=github)

**Like this plugin?** ⭐ Star the repo and share it with the OctoPrint community!
