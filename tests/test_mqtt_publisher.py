"""Unit tests for the MQTT publisher.

Tests the publishing through the shared MQTT core (OctoPrint-MQTT helpers),
topic building, publish throttling, state transitions, and Home Assistant
autodiscovery.
"""

from __future__ import annotations

import json
import time
from typing import Any
from unittest.mock import Mock

import pytest

from octoprint_temp_eta import mqttcore
from octoprint_temp_eta.mqtt_publisher import MqttPublisher


class DummyLogger:
    """Minimal logger test double collecting formatted messages."""

    def __init__(self) -> None:
        self.info_calls: list[str] = []
        self.warning_calls: list[str] = []
        self.error_calls: list[str] = []
        self.debug_calls: list[str] = []

    def info(self, msg: str, *args: Any) -> None:
        """Record an info log message for later assertions."""
        self.info_calls.append(msg % args if args else msg)

    def warning(self, msg: str, *args: Any) -> None:
        """Record a warning log message for later assertions."""
        self.warning_calls.append(msg % args if args else msg)

    def error(self, msg: str, *args: Any) -> None:
        """Record an error log message for later assertions."""
        self.error_calls.append(msg % args if args else msg)

    def exception(self, msg: str, *args: Any) -> None:
        """Record an exception log message for later assertions."""
        self.error_calls.append(msg % args if args else msg)

    def debug(self, msg: str, *args: Any) -> None:
        """Record a debug log message for later assertions."""
        self.debug_calls.append(msg % args if args else msg)


class Clock:
    """Monotonic clock test double."""

    def __init__(self) -> None:
        self.value = 1000.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        """Move the clock forward."""
        self.value += seconds


class MqttPublisherHarness(MqttPublisher):
    """Publisher variant exposing controlled helpers for tests."""

    def set_internal_state(self, **values: Any) -> None:
        """Set publisher internals through a dedicated test-only helper."""
        for name, value in values.items():
            setattr(self, f"_{name}", value)

    def get_internal_state(self, name: str) -> Any:
        """Read publisher internals through a dedicated test-only helper."""
        return getattr(self, f"_{name}")

    def get_heater_state(self, heater: str) -> str | None:
        """Return tracked state for a heater."""
        return self._last_heater_state.get(heater)


class FakePluginManager:
    """plugin_manager test double serving configurable helpers."""

    def __init__(self, helpers: Any) -> None:
        self._helpers = helpers
        self.requested: list[tuple[Any, ...]] = []

    def get_helpers(self, *args: Any) -> Any:
        """Record the request and return the configured helpers."""
        self.requested.append(args)
        return self._helpers


class FakeBroker:
    """Keeps retained messages and delivers to subscribed callbacks."""

    def __init__(self) -> None:
        self.retained: dict[str, Any] = {}
        self.subscriptions: list[tuple[str, Any]] = []

    def publish(
        self, topic: str, payload: Any, retained: Any = None, **_kwargs: Any
    ) -> bool:
        """Remember retained messages like a broker does."""
        if retained:
            if payload == "":
                self.retained.pop(topic, None)
            else:
                self.retained[topic] = payload
        return True

    def subscribe(self, topic: str, callback: Any, *_args: Any) -> None:
        """Record a subscription."""
        self.subscriptions.append((topic, callback))

    def deliver(self, topic: str, payload: bytes, retained: bool = False) -> None:
        """Hand a message to the callback subscribed to exactly that topic."""
        for subscribed, callback in self.subscriptions:
            if subscribed == topic:
                callback(topic, payload, retained=retained, qos=0)


HEATERS = ["tool0", "bed"]


@pytest.fixture(name="test_logger")
def fixture_test_logger() -> DummyLogger:
    """Create a dummy logger for testing."""
    return DummyLogger()


@pytest.fixture(name="clock")
def fixture_clock() -> Clock:
    """Create a controllable monotonic clock."""
    return Clock()


@pytest.fixture(name="publisher")
def fixture_publisher(test_logger: DummyLogger, clock: Clock) -> MqttPublisherHarness:
    """Create a testable MQTT publisher instance."""
    return MqttPublisherHarness(
        test_logger,
        plugin_version="1.2.3",
        clock=clock,
        wallClock=clock,
        rng=lambda: 0.0,
    )


@pytest.fixture(name="broker")
def fixture_broker() -> FakeBroker:
    """Create a fake broker."""
    return FakeBroker()


@pytest.fixture(name="fake_publish")
def fixture_fake_publish(broker: FakeBroker) -> Mock:
    """Create a fake mqtt_publish helper reporting success."""
    return Mock(side_effect=broker.publish)


def _connect(
    publisher: MqttPublisherHarness,
    fake_publish: Mock,
    broker: FakeBroker | None = None,
    clock: Clock | None = None,
    **settings: Any,
) -> None:
    """Configure the publisher, start it on the fake helpers and let it settle."""
    config: dict[str, Any] = {
        "mqtt_enabled": True,
        "mqtt_base_topic": "octoprint/temp_eta",
        "mqtt_instance_name": "",
        "mqtt_append_instance": False,
        "mqtt_qos": 0,
        "mqtt_retain": False,
        "mqtt_publish_interval": 0.0,
    }
    config.update(settings)
    publisher.configure(config)
    helpers: dict[str, Any] = {"mqtt_publish": fake_publish}
    if broker is not None:
        helpers["mqtt_subscribe"] = broker.subscribe
    publisher.initialize(
        FakePluginManager(helpers), lwt="octoprint/mqtt", heaters=lambda: list(HEATERS)
    )
    # Past the start-up delay; the start-up publish is not part of the tests.
    publisher.get_internal_state("core")._quietUntil = 0.0
    publisher.get_internal_state("core")._fullDue = None
    publisher.tick()
    fake_publish.reset_mock()


def _topics(fake_publish: Mock) -> list[str]:
    return [call.args[0] for call in fake_publish.call_args_list]


# ---------------------------------------------------------------- lifecycle


def test_initialization_defaults(publisher: MqttPublisherHarness) -> None:
    """Publisher initializes disabled without a helper."""
    assert publisher.is_mqtt_plugin_available() is False
    assert publisher.is_operational() is False
    assert publisher.get_internal_state("identity").topic == "octoprint/temp_eta"


def test_initialize_acquires_helpers(
    publisher: MqttPublisherHarness, fake_publish: Mock, test_logger: DummyLogger
) -> None:
    """initialize() acquires the publish and subscribe helpers when available."""
    manager = FakePluginManager({"mqtt_publish": fake_publish})

    publisher.initialize(manager)

    assert publisher.is_mqtt_plugin_available() is True
    assert manager.requested == [("mqtt", "mqtt_publish", "mqtt_subscribe")]
    assert any("available" in msg for msg in test_logger.info_calls)


@pytest.mark.parametrize("helpers", [None, {}, {"other": object()}])
def test_initialize_without_helper(
    publisher: MqttPublisherHarness, test_logger: DummyLogger, helpers: Any
) -> None:
    """initialize() tolerates a missing MQTT plugin."""
    publisher.initialize(FakePluginManager(helpers))

    assert publisher.is_mqtt_plugin_available() is False
    assert any("not available" in msg for msg in test_logger.info_calls)


def test_initialize_survives_helper_query_error(
    publisher: MqttPublisherHarness,
) -> None:
    """initialize() never raises when get_helpers is broken."""
    manager = Mock()
    manager.get_helpers.side_effect = AttributeError("boom")

    publisher.initialize(manager)

    assert publisher.is_mqtt_plugin_available() is False


def test_is_operational_requires_helper_and_enabled(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """is_operational() is True only with helper present and enabled."""
    assert publisher.is_operational() is False

    _connect(publisher, fake_publish)
    assert publisher.is_operational() is True

    publisher.configure({"mqtt_enabled": False})
    assert publisher.is_operational() is False
    assert publisher.is_mqtt_plugin_available() is True


def test_initialize_subscribes_to_announcements(
    publisher: MqttPublisherHarness, fake_publish: Mock, broker: FakeBroker
) -> None:
    """Only announcement topics are subscribed; nothing controls the plugin."""
    _connect(publisher, fake_publish, broker)

    assert sorted(topic for topic, _ in broker.subscriptions) == [
        "homeassistant/+/temp_eta_octoprint/+/config",
        "homeassistant/status",
        "octoprint/mqtt",
        "octoprint/temp_eta/status",
    ]


# ---------------------------------------------------------------- configure


def test_configure_reads_settings(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """configure() applies publishing settings."""
    _connect(
        publisher,
        fake_publish,
        mqtt_qos=2,
        mqtt_retain=True,
        mqtt_publish_interval=5.0,
        mqtt_discovery_enabled=True,
        mqtt_discovery_prefix="ha/",
    )

    identity = publisher.get_internal_state("identity")
    assert publisher.get_internal_state("qos") == 2
    assert publisher.get_internal_state("retain") is True
    assert publisher.get_internal_state("publish_interval") == 5.0
    assert identity.discovery is True
    assert identity.prefix == "ha"


def test_configure_tolerates_invalid_numeric_settings(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """configure() falls back to defaults for garbage numeric values."""
    _connect(
        publisher,
        fake_publish,
        mqtt_qos="not-a-number",
        mqtt_publish_interval=float("inf"),
    )

    assert publisher.get_internal_state("qos") == 0
    assert publisher.get_internal_state("publish_interval") == 1.0


def test_configure_clamps_numeric_settings(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """configure() clamps qos and interval into their valid ranges."""
    _connect(publisher, fake_publish, mqtt_qos=7, mqtt_publish_interval=99999.0)

    assert publisher.get_internal_state("qos") == 2
    assert publisher.get_internal_state("publish_interval") == 3600.0


# ------------------------------------------------------------ topic building


@pytest.mark.parametrize(
    ("settings", "topic"),
    [
        ({}, "octoprint/temp_eta/bed/eta"),
        ({"mqtt_base_topic": "home/eta/"}, "home/eta/bed/eta"),
        ({"mqtt_base_topic": "/a/+/#/"}, "a/bed/eta"),
        ({"mqtt_base_topic": ""}, "octoprint/temp_eta/bed/eta"),
        (
            {"mqtt_instance_name": "K9 Box", "mqtt_append_instance": True},
            "octoprint/temp_eta/k9_box/bed/eta",
        ),
        (
            {"mqtt_instance_name": "K9", "mqtt_append_instance": False},
            "octoprint/temp_eta/bed/eta",
        ),
    ],
)
def test_topics(
    publisher: MqttPublisherHarness,
    fake_publish: Mock,
    settings: dict[str, Any],
    topic: str,
) -> None:
    """The instance name goes into the topic as a slug, when switched on."""
    _connect(publisher, fake_publish, **settings)

    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)

    assert _topics(fake_publish)[0] == topic


def test_publish_eta_update_disabled(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """No publish happens when MQTT is disabled."""
    _connect(publisher, fake_publish, mqtt_enabled=False)

    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)

    fake_publish.assert_not_called()


def test_publish_eta_update_without_helper(
    publisher: MqttPublisherHarness,
) -> None:
    """No publish (and no error) happens when the helper is missing."""
    publisher.configure({"mqtt_enabled": True})
    publisher.initialize(FakePluginManager(None))

    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)

    assert publisher.get_heater_state("bed") is None


def test_publish_eta_update_delegates_to_helper(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """ETA updates are published via the helper with the raw dict payload."""
    _connect(publisher, fake_publish, mqtt_qos=1, mqtt_retain=True)

    publisher.publish_eta_update(
        heater="bed",
        eta=42.5,
        eta_kind="heating",
        target=60.0,
        actual=30.0,
        cooldown_target=None,
    )

    topics = [call.args[0] for call in fake_publish.call_args_list]
    assert "octoprint/temp_eta/bed/eta" in topics
    eta_call = fake_publish.call_args_list[topics.index("octoprint/temp_eta/bed/eta")]
    payload = eta_call.args[1]
    assert isinstance(payload, dict)
    assert payload["heater"] == "bed"
    assert payload["eta_seconds"] == 42.5
    assert payload["eta_kind"] == "heating"
    assert payload["target"] == 60.0
    assert payload["actual"] == 30.0
    assert payload["state"] == "heating"
    assert eta_call.kwargs["retained"] is True
    assert eta_call.kwargs["qos"] == 1
    assert eta_call.kwargs["allow_queueing"] is False


def test_publish_state_transition_event(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """State changes publish an additional state_change event."""
    _connect(publisher, fake_publish)

    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)
    publisher.publish_eta_update("bed", None, None, 60.0, 59.5)

    topics = [call.args[0] for call in fake_publish.call_args_list]
    assert topics.count("octoprint/temp_eta/bed/state_change") == 2
    last_event = fake_publish.call_args_list[-1].args[1]
    assert last_event["state"] == "at_target"
    assert last_event["previous_state"] == "heating"
    assert publisher.get_heater_state("bed") == "at_target"


def test_publish_no_state_event_when_unchanged(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """No state_change event is published when the state stays the same."""
    _connect(publisher, fake_publish)

    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)
    publisher.publish_eta_update("bed", 41.0, "heating", 60.0, 31.0)

    topics = [call.args[0] for call in fake_publish.call_args_list]
    assert topics.count("octoprint/temp_eta/bed/state_change") == 1


def _state_events(fake_publish: Mock, heater: str = "bed") -> list[dict]:
    """Return the payloads of all state_change events for a heater."""
    topic = f"octoprint/temp_eta/{heater}/state_change"
    return [call.args[1] for call in fake_publish.call_args_list if call.args[0] == topic]


def test_state_holds_heating_until_target_is_reached(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """The last degrees before the target (no ETA any more) stay "heating"."""
    _connect(publisher, fake_publish)

    publisher.publish_eta_update("tool0", 20.0, "heating", 150.0, 100.0)
    publisher.publish_eta_update("tool0", None, None, 150.0, 146.0)
    assert publisher.get_heater_state("tool0") == "heating"
    publisher.publish_eta_update("tool0", None, None, 150.0, 149.5)

    events = _state_events(fake_publish, "tool0")
    assert [e["state"] for e in events] == ["heating", "at_target"]
    assert events[-1]["previous_state"] == "heating"
    eta_payload = fake_publish.call_args_list[-2].args[1]
    assert eta_payload["state"] == "at_target"


def test_state_at_target_survives_swing_around_target(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """A bed swinging 49-51 °C around 50 °C publishes at_target only once."""
    _connect(publisher, fake_publish)

    for actual in (49.6, 51.2, 50.1, 48.9, 50.97, 51.4, 50.2):
        publisher.publish_eta_update("bed", None, None, 50.0, actual)
        assert publisher.get_heater_state("bed") == "at_target"

    events = _state_events(fake_publish)
    assert [e["state"] for e in events] == ["at_target"]
    eta_states = [
        call.args[1]["state"]
        for call in fake_publish.call_args_list
        if call.args[0] == "octoprint/temp_eta/bed/eta"
    ]
    assert set(eta_states) == {"at_target"}


def test_state_at_target_drops_beyond_hold_band(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """A real drop away from the target ends at_target."""
    _connect(publisher, fake_publish)

    publisher.publish_eta_update("bed", None, None, 50.0, 50.0)
    publisher.publish_eta_update("bed", None, None, 50.0, 45.0)
    assert publisher.get_heater_state("bed") is None
    publisher.publish_eta_update("bed", None, None, 50.0, 49.8)

    events = _state_events(fake_publish)
    assert [e["state"] for e in events] == ["at_target", "at_target"]
    assert events[-1]["previous_state"] is None


def test_state_resets_when_target_changes(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """Turning the heater off (target changes) without cooldown ETA is idle."""
    _connect(publisher, fake_publish)

    publisher.publish_eta_update("tool0", None, None, 210.0, 210.0)
    publisher.publish_eta_update("tool0", None, None, 0.0, 208.0)
    assert publisher.get_heater_state("tool0") is None

    eta_payload = fake_publish.call_args_list[-1].args[1]
    assert eta_payload["state"] is None
    assert len(_state_events(fake_publish, "tool0")) == 1


@pytest.mark.parametrize(
    ("before", "target", "actual", "phase"),
    [
        (210.0, 0.0, 208.0, "cooling"),  # switched off
        (0.0, 55.0, 40.0, "heating"),  # switched on
        (170.0, 210.0, 171.0, "heating"),  # target raised
    ],
)
def test_state_follows_a_new_target_before_the_first_eta(
    publisher: MqttPublisherHarness,
    fake_publish: Mock,
    before: float,
    target: float,
    actual: float,
    phase: str,
) -> None:
    """A slow heater has no ETA for up to a minute, but is on its way already."""
    _connect(publisher, fake_publish)

    publisher.publish_eta_update("tool0", None, None, before, before)
    publisher.publish_eta_update("tool0", None, None, target, actual, phase=phase)
    assert publisher.get_heater_state("tool0") == phase
    # The first ETA is no change of the state any more.
    publisher.publish_eta_update("tool0", 90.0, phase, target, actual, phase=phase)

    events = _state_events(fake_publish, "tool0")
    assert [e["state"] for e in events] == ["at_target", phase]
    assert events[-1]["previous_state"] == "at_target"


def test_heater_that_was_off_all_along_is_not_cooling(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """A chamber in a warm room stays above its goal without ever having been heated."""
    _connect(publisher, fake_publish)

    for _ in range(3):
        publisher.publish_eta_update("chamber", None, None, 0.0, 33.0, 30.0, "cooling")

    assert publisher.get_heater_state("chamber") is None
    assert _state_events(fake_publish, "chamber") == []


def test_publish_cooled_down_state(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """Cooldown completion is detected as cooled_down state."""
    _connect(publisher, fake_publish)

    publisher.publish_eta_update("bed", 100.0, "cooling", 0.0, 60.0, 25.0)
    publisher.publish_eta_update("bed", None, None, 0.0, 25.2, 25.0)

    assert publisher.get_heater_state("bed") == "cooled_down"


def test_publish_interval_throttling(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """Publishes are throttled per publish interval."""
    _connect(publisher, fake_publish, mqtt_publish_interval=100.0)

    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)
    publisher.publish_eta_update("bed", 41.0, "heating", 60.0, 31.0)

    eta_topics = [
        call.args[0]
        for call in fake_publish.call_args_list
        if call.args[0].endswith("/eta")
    ]
    assert eta_topics == ["octoprint/temp_eta/bed/eta"]


def test_publish_interval_is_tracked_per_heater(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """One heater's publish never consumes another heater's slot."""
    _connect(publisher, fake_publish, mqtt_publish_interval=100.0)

    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)
    publisher.publish_eta_update("tool0", 21.0, "heating", 200.0, 100.0)

    eta_topics = [
        call.args[0]
        for call in fake_publish.call_args_list
        if call.args[0].endswith("/eta")
    ]
    assert eta_topics == [
        "octoprint/temp_eta/bed/eta",
        "octoprint/temp_eta/tool0/eta",
    ]


def test_publish_interval_expiry_allows_next_publish(
    publisher: MqttPublisherHarness, fake_publish: Mock
) -> None:
    """A publish goes through again after the interval expired."""
    _connect(publisher, fake_publish, mqtt_publish_interval=100.0)

    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)
    publisher.set_internal_state(last_published_time={"bed": time.time() - 101.0})
    publisher.publish_eta_update("bed", 41.0, "heating", 60.0, 31.0)

    eta_topics = [
        call.args[0]
        for call in fake_publish.call_args_list
        if call.args[0].endswith("/eta")
    ]
    assert len(eta_topics) == 2


def test_publish_helper_returning_false_logs_debug(
    publisher: MqttPublisherHarness, test_logger: DummyLogger
) -> None:
    """A helper returning False (broker offline) is logged at debug."""
    fake_publish = Mock(return_value=False)
    _connect(publisher, fake_publish)

    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)

    assert any("not connected" in msg for msg in test_logger.debug_calls)


def test_publish_helper_exception_is_swallowed(
    publisher: MqttPublisherHarness, test_logger: DummyLogger
) -> None:
    """Helper errors never escape into the caller."""
    fake_publish = Mock(side_effect=RuntimeError("boom"))
    _connect(publisher, fake_publish)

    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)

    assert any("boom" in msg for msg in test_logger.warning_calls)


# ---------------------------------------------------------------- discovery


def _configs(broker: FakeBroker) -> dict[str, dict[str, Any]]:
    return {
        topic: json.loads(payload)
        for topic, payload in broker.retained.items()
        if topic.endswith("/config")
    }


def test_discovery_configs(
    publisher: MqttPublisherHarness, fake_publish: Mock, broker: FakeBroker
) -> None:
    """Discovery configs keep their topics and unique ids."""
    _connect(
        publisher,
        fake_publish,
        broker,
        mqtt_instance_name="K9",
        mqtt_append_instance=True,
        mqtt_discovery_enabled=True,
    )

    configs = _configs(broker)
    assert len(configs) == len(HEATERS) * len(MqttPublisher.SENSOR_DEFINITIONS)
    config = configs["homeassistant/sensor/temp_eta_k9/bed_eta_seconds/config"]
    assert config["unique_id"] == "temp_eta_k9_bed_eta_seconds"
    assert config["name"] == "bed ETA"
    assert config["state_topic"] == "octoprint/temp_eta/k9/bed/eta"
    assert config["availability_topic"] == "octoprint/temp_eta/k9/status"
    assert config["device"]["identifiers"] == ["temp_eta_k9"]
    assert config["device"]["name"] == "TempETA (K9)"
    assert config["device"]["sw_version"] == "1.2.3"
    assert broker.retained["octoprint/temp_eta/k9/status"] == "online"


def test_discovery_requires_enabled_and_discovery(
    publisher: MqttPublisherHarness, fake_publish: Mock, broker: FakeBroker
) -> None:
    """No discovery configs without MQTT or without the discovery switch."""
    _connect(publisher, fake_publish, broker, mqtt_discovery_enabled=False)
    assert _configs(broker) == {}


def test_discovery_without_an_instance_keeps_the_old_ids(
    publisher: MqttPublisherHarness, fake_publish: Mock, broker: FakeBroker
) -> None:
    """Without an instance name the ids stay temp_eta_octoprint_*."""
    _connect(publisher, fake_publish, broker, mqtt_discovery_enabled=True)
    assert "homeassistant/sensor/temp_eta_octoprint/bed_state/config" in _configs(broker)


def test_turning_discovery_off_clears_the_configs(
    publisher: MqttPublisherHarness, fake_publish: Mock, broker: FakeBroker
) -> None:
    """Switching discovery off removes the retained configs."""
    _connect(publisher, fake_publish, broker, mqtt_discovery_enabled=True)
    assert _configs(broker)

    publisher.configure(
        {
            "mqtt_enabled": True,
            "mqtt_base_topic": "octoprint/temp_eta",
            "mqtt_instance_name": "",
            "mqtt_append_instance": False,
            "mqtt_discovery_enabled": False,
        }
    )
    publisher.tick()

    assert _configs(broker) == {}


def test_a_removed_heater_loses_its_entities(
    publisher: MqttPublisherHarness, fake_publish: Mock, broker: FakeBroker
) -> None:
    """Heaters no longer in the profile are cleared."""
    _connect(publisher, fake_publish, broker, mqtt_discovery_enabled=True)

    HEATERS.remove("bed")
    try:
        publisher.tick()
    finally:
        HEATERS.append("bed")

    assert not any("/bed_" in topic for topic in _configs(broker))
    assert any("/tool0_" in topic for topic in _configs(broker))


def test_home_assistant_restart_sends_the_last_eta_again(
    publisher: MqttPublisherHarness,
    fake_publish: Mock,
    broker: FakeBroker,
    clock: Clock,
) -> None:
    """After Home Assistant's birth message the last ETA goes out again."""
    _connect(publisher, fake_publish, broker, mqtt_discovery_enabled=True)
    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)
    fake_publish.reset_mock()

    broker.deliver("homeassistant/status", b"online")
    publisher.tick()
    clock.advance(mqttcore.REPUBLISH_DELAY)
    publisher.tick()

    topics = _topics(fake_publish)
    assert "octoprint/temp_eta/bed/eta" in topics
    assert "homeassistant/sensor/temp_eta_octoprint/bed_eta_seconds/config" in topics


def test_a_new_instance_name_moves_the_topics(
    publisher: MqttPublisherHarness, fake_publish: Mock, broker: FakeBroker
) -> None:
    """Retained topics of the old instance are cleared after a rename."""
    _connect(
        publisher,
        fake_publish,
        broker,
        mqtt_instance_name="K9",
        mqtt_append_instance=True,
        mqtt_retain=True,
    )
    publisher.publish_eta_update("bed", 42.0, "heating", 60.0, 30.0)
    assert "octoprint/temp_eta/k9/bed/eta" in broker.retained

    publisher.configure(
        {
            "mqtt_enabled": True,
            "mqtt_base_topic": "octoprint/temp_eta",
            "mqtt_instance_name": "Box",
            "mqtt_append_instance": True,
            "mqtt_retain": True,
        }
    )
    publisher.tick()

    assert "octoprint/temp_eta/k9/bed/eta" not in broker.retained
    assert "octoprint/temp_eta/k9/status" not in broker.retained
    assert "octoprint/temp_eta/box/bed/eta" in broker.retained


def test_status_info_and_shutdown(
    publisher: MqttPublisherHarness, fake_publish: Mock, broker: FakeBroker
) -> None:
    """The status line data and the offline status on shutdown."""
    _connect(publisher, fake_publish, broker, mqtt_discovery_enabled=True)
    info = publisher.status_info()
    assert info["pluginInstalled"] is True
    assert info["connected"] is True
    assert info["entities"] == len(HEATERS) * len(MqttPublisher.SENSOR_DEFINITIONS)

    publisher.shutdown()

    assert broker.retained["octoprint/temp_eta/status"] == "offline"


def test_tick_never_raises(
    publisher: MqttPublisherHarness, fake_publish: Mock, test_logger: DummyLogger
) -> None:
    """A failing heater lookup is logged and the timer keeps running."""
    _connect(publisher, fake_publish, mqtt_discovery_enabled=True)

    def broken() -> list[str]:
        raise ValueError("no profile")

    publisher.set_internal_state(heaters=broken)
    publisher.tick()

    assert any("heaters" in msg for msg in test_logger.debug_calls)


def test_start_timer_runs_the_tick(
    publisher: MqttPublisherHarness, monkeypatch: Any
) -> None:
    """The timer thread calls tick() until shutdown."""
    ticked = []
    monkeypatch.setattr("octoprint_temp_eta.mqtt_publisher.TICK_INTERVAL", 0.01)
    publisher.tick = lambda: ticked.append(1)  # type: ignore[method-assign]

    publisher.start_timer()
    deadline = time.time() + 2.0
    while not ticked and time.time() < deadline:
        time.sleep(0.01)
    publisher.shutdown()

    assert ticked
