# MQTT

Temperature ETA can publish every ETA and every state change over MQTT, for example for
Home Assistant. All publishing goes through the
[OctoPrint-MQTT plugin](https://plugins.octoprint.org/plugins/mqtt/), which owns the broker
connection (host, port, credentials, TLS). Home Assistant must use the same broker, directly
or through a bridge.

The MQTT tab looks and works the same in Temperature ETA, Spool Manager Extended and
Maintenance Manager Pro Plus. A status line at the top shows whether OctoPrint-MQTT is
installed, whether the broker accepts the messages and how many entities Home Assistant
received.

## Settings

| Setting                              | Key                      | Default              | Description                                                                 |
| ------------------------------------ | ------------------------ | -------------------- | --------------------------------------------------------------------------- |
| Publish via MQTT                     | `mqtt_enabled`           | off                  | Master switch.                                                              |
| Base topic                           | `mqtt_base_topic`        | `octoprint/temp_eta` | Root of all topics.                                                         |
| Append the instance name             | `mqtt_append_instance`   | on                   | Add the instance name to the topics; needed when several instances share a broker. |
| Instance name                        | `mqtt_instance_name`     | set on first start  | From the appearance title, else the host name. Used in lower case with `_` for spaces and other characters. |
| QoS                                  | `mqtt_qos`               | `0`                  | 0 at most once, 1 at least once, 2 exactly once.                            |
| Retain state messages                | `mqtt_retain`            | off                  | New subscribers receive the last message.                                   |
| Minimum interval                     | `mqtt_publish_interval`  | `1.0` s              | Minimum time between publishes, per heater.                                 |
| Announce as a Home Assistant device  | `mqtt_discovery_enabled` | off                  | Publish retained discovery configs for the per-heater ETA sensors.          |
| Discovery prefix                     | `mqtt_discovery_prefix`  | `homeassistant`      | Home Assistant's discovery prefix.                                          |

**Active topics** in the tab lists the resulting topics live. Older Temperature ETA broker settings
are removed automatically on upgrade.

## Topics

`{active_topic}` is `{base_topic}/{instance}`, or just `{base_topic}` with **Append the
instance name** off.

| Topic                                 | Content                                                     |
| ------------------------------------- | ----------------------------------------------------------- |
| `{active_topic}/{heater}/eta`         | ETA updates per heater.                                     |
| `{active_topic}/{heater}/state_change` | Only on transitions: heating, cooling, at target, cooled down. |
| `{active_topic}/status`               | `online` while OctoPrint runs, `offline` after it stopped (always retained). |

The state follows a new target at once, also while there is no ETA yet: a chamber takes
about a minute to get its first one. With **Hide ETA while printing** on, `eta_seconds` and
`eta_kind` are `null` during a print; temperatures and state go on.

ETA update:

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

State change:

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

## Home Assistant

With **Announce as a Home Assistant device** on, the per-heater ETA sensors appear as the
device *TempETA (instance)*. They are announced again when Home Assistant or the broker
restarts (together with the last ETA of every heater), heaters the printer profile no longer
has are removed, and the sensors are unavailable while OctoPrint is stopped. After a crash or
a power cut they stay available until OctoPrint is back.

Messages are not queued while OctoPrint-MQTT is disconnected from the broker: stale ETAs
would mislead consumers, so they are dropped.
