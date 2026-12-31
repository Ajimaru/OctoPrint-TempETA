# pylint: disable=line-too-long
"""MQTT publisher for Temperature ETA plugin.

Publishes through the OctoPrint-MQTT plugin; broker host, credentials and TLS
are configured there. The shared core (mqttcore.py) adds a retained
online/offline status topic, keeps the Home Assistant discovery configs in step
with the broker and publishes everything again after Home Assistant or the
broker restarts. Integration is read-only: the plugin subscribes only to those
announcements and cannot be controlled via MQTT.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable, ClassVar

from .mqttcore import (
    DEFAULT_PREFIX,
    Identity,
    MqttCore,
    cleanTopic,
    coerceFloat,
    coerceInt,
)

# A heater counts as "at_target" within this many degrees of its target ...
AT_TARGET_ENTER_DELTA = 1.0
# ... and keeps that state until it drifts further than this. Without the gap
# a bed swinging around its target (bang-bang/PID, e.g. 49-51 °C at 50 °C)
# toggles at_target on and off every few seconds.
AT_TARGET_HOLD_DELTA = 3.0

DEFAULT_BASE_TOPIC = "octoprint/temp_eta"
NODE = "temp_eta"
PRODUCT = "TempETA"
MODEL = "OctoPrint-TempETA"
SUPPORT_URL = "https://github.com/Ajimaru/OctoPrint-TempETA"
TICK_INTERVAL = 1.0


class MqttPublisher:
    """Thread-safe MQTT publisher on top of the shared MQTT core.

    Keeps the payload format of ``{topic}/{heater}/eta`` and
    ``{topic}/{heater}/state_change``, including per-heater publish
    throttling and state transition events.
    """

    # object-id -> (display name, extra Home Assistant discovery config attributes)
    SENSOR_DEFINITIONS: ClassVar[dict[str, tuple[str, dict[str, Any]]]] = {
        "eta_seconds": (
            "ETA",
            {
                "value_template": "{{ value_json.eta_seconds }}",
                "unit_of_measurement": "s",
                "icon": "mdi:timer-sand",
            },
        ),
        "state": (
            "State",
            {
                "value_template": "{{ value_json.state if value_json.state else 'idle' "
                "}}",
                "icon": "mdi:thermometer-lines",
            },
        ),
        "actual": (
            "Temperature",
            {
                "value_template": "{{ value_json.actual }}",
                "unit_of_measurement": "°C",
                "device_class": "temperature",
                "state_class": "measurement",
                "icon": "mdi:thermometer",
            },
        ),
        "target": (
            "Target temperature",
            {
                "value_template": "{{ value_json.target }}",
                "unit_of_measurement": "°C",
                "device_class": "temperature",
                "icon": "mdi:thermometer-chevron-up",
            },
        ),
    }

    def __init__(
        self,
        logger: Any,
        plugin_version: str = "",
        clock: Callable[[], float] = time.monotonic,
        **core_options: Any,
    ):
        """Initialize the publisher.

        Args:
            logger: Logger instance for debug/info messages
            plugin_version: Plugin version, used in discovery device info
            clock: Monotonic clock, replaceable in tests
            core_options: Extra arguments for the shared core (tests)
        """
        self._logger = logger
        self._plugin_version = plugin_version
        self._lock = threading.Lock()
        self._core = MqttCore(
            logger, stateTopics=self._state_topics, clock=clock, **core_options
        )

        self._enabled = False
        self._identity = Identity(NODE, DEFAULT_BASE_TOPIC, "", append=False)
        self._qos = 0
        self._retain = False
        self._publish_interval = 1.0
        self._started = False
        self._heaters: Callable[[], list[str]] = list

        # State tracking for state transition events.
        # Publish throttling is tracked per heater: a shared timestamp would let
        # the first heater in every broadcast batch consume the publish slot and
        # permanently starve the others.
        self._last_published_time: dict[str, float] = {}
        self._last_heater_state: dict[str, str | None] = {}
        self._last_heater_target: dict[str, float | None] = {}
        # Last ETA message per heater, sent again after a reconnect.
        self._last_payloads: dict[str, dict[str, Any]] = {}

        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------ lifecycle

    def initialize(
        self,
        plugin_manager: Any,
        lwt: str | None = None,
        heaters: Callable[[], list[str]] | None = None,
    ) -> None:
        """Take the OctoPrint-MQTT helpers and subscribe.

        Call from the plugin's ``initialize()``: OctoPrint-MQTT connects later
        and subscribes then.

        Args:
            plugin_manager: OctoPrint plugin manager instance
            lwt: OctoPrint-MQTT's last-will topic, see mqttcore.lwtTopic()
            heaters: Returns the heater names to announce to Home Assistant
        """
        if heaters is not None:
            self._heaters = heaters
        with self._lock:
            identity, enabled = self._identity, self._enabled
            qos, retain = self._qos, self._retain
        self._core.start(
            plugin_manager, identity, enabled, qos=qos, retain=retain, lwt=lwt
        )
        self._started = True
        if self._core.available:
            self._logger.info("MQTT plugin helper found, MQTT publishing available")
        else:
            self._logger.info(
                "OctoPrint-MQTT plugin not available, MQTT publishing disabled. "
                "Install and enable the OctoPrint-MQTT plugin to use MQTT features."
            )

    def start_timer(self) -> None:
        """Run tick() once a second on a daemon thread."""
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="TempETA-MQTT", daemon=True
        )
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.wait(TICK_INTERVAL):
            self.tick()

    def shutdown(self) -> None:
        """Mark the instance offline and stop the timer."""
        self._stop.set()
        self._core.shutdown()

    def is_mqtt_plugin_available(self) -> bool:
        """Check whether the OctoPrint-MQTT publish helper was acquired.

        Returns:
            bool: True if the OctoPrint-MQTT plugin is installed and enabled
        """
        return self._core.available

    def is_operational(self) -> bool:
        """Check whether publishing is enabled and the helper is available."""
        with self._lock:
            return self._core.available and self._enabled

    def status_info(self) -> dict[str, Any]:
        """What the settings dialog shows about the connection."""
        return self._core.statusInfo()

    def configure(self, settings: dict[str, Any]) -> None:
        """Update MQTT configuration from plugin settings.

        Args:
            settings: Dictionary with MQTT configuration keys
        """
        with self._lock:
            self._enabled = bool(settings.get("mqtt_enabled", False))
            self._identity = Identity(
                NODE,
                cleanTopic(settings.get("mqtt_base_topic"), DEFAULT_BASE_TOPIC),
                str(settings.get("mqtt_instance_name") or "").strip(),
                append=bool(settings.get("mqtt_append_instance", True)),
                prefix=str(settings.get("mqtt_discovery_prefix") or "") or DEFAULT_PREFIX,
                discovery=bool(settings.get("mqtt_discovery_enabled", False)),
            )
            self._qos = coerceInt(settings.get("mqtt_qos"), 0, 0, 2)
            self._retain = bool(settings.get("mqtt_retain", False))
            self._publish_interval = coerceFloat(
                settings.get("mqtt_publish_interval"), 1.0, 0.0, 3600.0
            )
            identity, enabled = self._identity, self._enabled
            qos, retain = self._qos, self._retain
        if self._started:
            self._core.reconfigure(identity, enabled, qos=qos, retain=retain)

    # ------------------------------------------------------------ topics

    def _state_topics(self, identity: Identity) -> list[str]:
        """Retained topics of an identity, cleared when they move."""
        topics = []
        for heater in self._safe_heaters():
            topics.append(f"{identity.topic}/{heater}/eta")
            topics.append(f"{identity.topic}/{heater}/state_change")
        return topics

    def _safe_heaters(self) -> list[str]:
        try:
            return list(self._heaters() or [])
        except Exception as e:  # noqa: BLE001  # pylint: disable=broad-except
            self._logger.debug("Could not determine the heaters: %s", str(e))
            return []

    def _build_discovery_payload(
        self, identity: Identity, heater: str, object_id: str
    ) -> dict[str, Any]:
        """Build a Home Assistant discovery config payload."""
        display_name, extra_config = self.SENSOR_DEFINITIONS[object_id]
        payload: dict[str, Any] = {
            "name": f"{heater} {display_name}",
            "unique_id": f"{identity.deviceId}_{heater}_{object_id}",
            "state_topic": f"{identity.topic}/{heater}/eta",
            "availability_topic": identity.statusTopic,
            "device": identity.device(PRODUCT, MODEL, self._plugin_version),
            "origin": {
                "name": MODEL,
                "sw_version": self._plugin_version,
                "support_url": SUPPORT_URL,
            },
        }
        payload.update(extra_config)
        return payload

    def desired_configs(self, identity: Identity) -> dict[str, str]:
        """Config topic to JSON payload per entity; empty while discovery is off."""
        if not identity.discovery:
            return {}
        configs = {}
        for heater in self._safe_heaters():
            for object_id in self.SENSOR_DEFINITIONS:
                topic = identity.configTopic("sensor", f"{heater}_{object_id}")
                configs[topic] = json.dumps(
                    self._build_discovery_payload(identity, heater, object_id),
                    sort_keys=True,
                )
        return configs

    # ------------------------------------------------------------ publishing

    def tick(self) -> None:
        """Keep the broker in step; after a reconnect send the last ETAs again."""
        try:
            identity = self._core.identity
            desired = self.desired_configs(identity) if identity is not None else None
            if self._core.tick(desired, True):
                with self._lock:
                    topic = self._identity.topic
                    payloads = list(self._last_payloads.items())
                for heater, payload in payloads:
                    self._core.publish(f"{topic}/{heater}/eta", payload)
        except Exception:  # pylint: disable=broad-except
            # The timer thread must not die.
            self._logger.exception("MQTT tick failed")

    def publish_eta_update(
        self,
        heater: str,
        eta: float | None,
        eta_kind: str | None,
        target: float | None,
        actual: float | None,
        cooldown_target: float | None = None,
        phase: str | None = None,
    ) -> None:
        """Publish ETA update for a heater.

        Args:
            heater: Heater name (bed, tool0, chamber)
            eta: ETA in seconds, or None
            eta_kind: "heating", "cooling", or None
            target: Target temperature
            actual: Actual temperature
            cooldown_target: Cooldown target temperature (if applicable)
            phase: "heating" or "cooling" while the heater is on its way, also as long as
                there is no ETA yet, or None
        """
        with self._lock:
            if not self._enabled or not self._core.available:
                return

            # Check if we should publish based on the per-heater interval
            now = time.time()
            if (
                now - self._last_published_time.get(heater, 0.0)
            ) < self._publish_interval:
                return

            self._last_published_time[heater] = now

            # Determine state for transition detection
            current_state = None
            if eta_kind == "heating" and eta is not None:
                current_state = "heating"
            elif eta_kind == "cooling" and eta is not None:
                current_state = "cooling"
            elif target is not None and actual is not None:
                if abs(target - actual) <= AT_TARGET_ENTER_DELTA:
                    current_state = "at_target"
                elif (
                    cooldown_target is not None
                    and actual is not None
                    and abs(cooldown_target - actual) <= AT_TARGET_ENTER_DELTA
                ):
                    current_state = "cooled_down"

            last_state = self._last_heater_state.get(heater)
            last_target = self._last_heater_target.get(heater)
            target_unchanged = target == last_target
            self._last_heater_target[heater] = target

            # Just switched on, switched off or sent to another target: the first
            # ETA takes a moment, for a chamber about a minute. Only then - a heater
            # that has been off all along is not cooling, however warm the room is.
            if current_state is None and last_target is not None and not target_unchanged:
                current_state = phase

            # No state could be derived from this sample - e.g. the last few
            # degrees before the target, where no ETA is shown any more, or a
            # bed swinging just outside the at_target band. While the target
            # stays the same, keep the last state instead of dropping to "no
            # state"; otherwise the state sensor flaps and every return to the
            # same state publishes another state_change.
            if (
                current_state is None
                and last_state is not None
                and target_unchanged
                and (
                    last_state != "at_target"
                    or (
                        target is not None
                        and actual is not None
                        and abs(target - actual) <= AT_TARGET_HOLD_DELTA
                    )
                )
            ):
                current_state = last_state

            # Detect state transitions
            state_changed = last_state != current_state
            self._last_heater_state[heater] = current_state

            # Build payload
            payload = {
                "heater": heater,
                "eta_seconds": eta,
                "eta_kind": eta_kind,
                "target": target,
                "actual": actual,
                "cooldown_target": cooldown_target,
                "timestamp": now,
                "state": current_state,
            }
            self._last_payloads[heater] = payload
            topic = self._identity.topic

        # Publish ETA data
        self._core.publish(f"{topic}/{heater}/eta", payload)

        # Publish state transition event if state changed
        if state_changed and current_state is not None:
            event_payload = {
                "heater": heater,
                "state": current_state,
                "previous_state": last_state,
                "timestamp": now,
                "actual": actual,
                "target": target,
            }
            self._core.publish(f"{topic}/{heater}/state_change", event_payload)

            self._logger.info(
                "MQTT: %s state changed from %s to %s",
                heater,
                last_state or "idle",
                current_state,
            )
