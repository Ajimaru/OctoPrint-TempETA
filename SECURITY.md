# Security Policy

## Supported versions

Security fixes are provided for the latest released version. Please make sure
you are running the most recent release before reporting an issue.

## Security model

How Temperature ETA handles data and connections:

- **Local calculation.** ETAs are computed from OctoPrint's temperature
  reports. The plugin stores no credentials and opens no network connections of
  its own.
- **Admin-only API.** The plugin's API (MQTT status, resetting the learned
  history and the settings) is limited to admins.
- **Local storage.** Learned heating histories are stored as JSON files per
  printer profile in the plugin's data folder.
- **MQTT.** Off by default. Publishing goes through the OctoPrint-MQTT plugin,
  which holds the broker connection and its credentials. The plugin subscribes
  only to announcements to publish again; nothing received over MQTT changes
  its state.

## Reporting a vulnerability

**Please do not open a public GitHub issue for security vulnerabilities.**

Report it privately through GitHub's
[private vulnerability reporting](https://github.com/Ajimaru/OctoPrint-TempETA/security/advisories/new)
or by email to **ajimaru_gdr [at] pm [dot] me**. Include:

- A description of the vulnerability and its potential impact.
- Steps to reproduce or a proof-of-concept (if safe to share).
- Any suggested mitigations you are aware of.

You will receive an acknowledgement of your report, followed by a status update
once it has been reviewed. If the issue is confirmed, a patch and coordinated
disclosure will follow as quickly as possible.

## Scope

Issues in scope for this project:

- Vulnerabilities in the plugin's backend (Python), templates and frontend
  assets.
- Authentication or authorization bypasses in the plugin's API endpoint.
- Arbitrary file read/write via plugin settings, history files or API.

Out of scope:

- Vulnerabilities in OctoPrint itself — please report those to the
  [OctoPrint project](https://github.com/OctoPrint/OctoPrint/security).
- Vulnerabilities in the OctoPrint-MQTT plugin or the MQTT broker — please
  report those to the respective project.
- Issues that require physical access to the OctoPrint host.
