"""OctoPrint Temperature ETA plugin implementation.

Contains the main plugin class, fallback stubs for type checking environments,
and runtime hooks used by OctoPrint.
"""

# pylint: disable=line-too-long

from __future__ import annotations

import json
import math
import re
import threading
import time
from collections import deque
from collections.abc import Mapping, Sequence
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

# Non-fatal error types tolerated in defensive paths. The temperature callback,
# settings access and persistence run inside OctoPrint's core loops and must
# never let an expected runtime error bubble out of the plugin.
_EXPECTED_ERRORS = (
    AttributeError,
    KeyError,
    OSError,
    RuntimeError,
    TypeError,
    ValueError,
)

# A heater this close to its target has arrived.
HOLD_BAND_C = 0.2

# A target that moves by less than this is still the same one.
TARGET_CHANGE_C = 0.5

# Room temperature as long as the plugin has not seen a lower one.
ASSUMED_ROOM_C = 25.0

# Readings below this are no room temperature: some printers report 0 while connecting.
COLDEST_ROOM_C = 10.0

# Version lives in pyproject.toml; read it back from the package metadata.
try:
    VERSION = _pkg_version("octoprint-temp-eta")
except PackageNotFoundError:  # pragma: no cover - package not installed
    VERSION = "0.0.0+unknown"

try:
    import octoprint.plugin  # type: ignore
except ModuleNotFoundError:  # pragma: no cover
    # Allow importing this module in environments where OctoPrint isn't installed
    # (e.g. CI or static analysis). The real runtime always provides these.
    class _OctoPrintPluginStubs:
        """Minimal stand-ins for OctoPrint plugin mixins when OctoPrint is absent."""

        class StartupPlugin:
            """Stub for octoprint.plugin.StartupPlugin."""

        class ShutdownPlugin:
            """Stub for octoprint.plugin.ShutdownPlugin."""

        class TemplatePlugin:
            """Stub for octoprint.plugin.TemplatePlugin."""

        class SettingsPlugin:
            """Stub for octoprint.plugin.SettingsPlugin."""

            def on_settings_save(self: Any, data: dict[str, Any]) -> dict[str, Any]:
                """Return settings data unchanged in non-OctoPrint environments."""
                return data

        class AssetPlugin:
            """Stub for octoprint.plugin.AssetPlugin."""

        class EventHandlerPlugin:
            """Stub for octoprint.plugin.EventHandlerPlugin."""

        class SimpleApiPlugin:
            """Stub for octoprint.plugin.SimpleApiPlugin."""

    class _OctoPrintStubs:
        """Container exposing plugin stubs under an octoprint-like namespace."""

        plugin = _OctoPrintPluginStubs

    octoprint = _OctoPrintStubs()  # type: ignore

try:
    # OctoPrint 2.0.x: octoprint.printer has a circular import with
    # octoprint.filemanager when it is the first of the two imported (only
    # hit outside a running server, e.g. in tests). Importing filemanager
    # first breaks the cycle; harmless on 1.x.
    import octoprint.filemanager  # type: ignore
    import octoprint.printer as octoprint_printer  # type: ignore
except ModuleNotFoundError:  # pragma: no cover

    class _OctoPrintPrinterStubs:
        """Container exposing printer stubs under an octoprint-like namespace."""

        class PrinterCallback:
            """Stub for octoprint.printer.PrinterCallback."""

    octoprint_printer = _OctoPrintPrinterStubs()  # type: ignore


# OctoPrint's mixin base classes don't ship type information. Provide typed
# aliases so Pylance accepts them as valid base classes.
StartupPluginBase: type[Any] = getattr(octoprint.plugin, "StartupPlugin", object)  # type: ignore[attr-defined]  # noqa: E501
ShutdownPluginBase: type[Any] = getattr(octoprint.plugin, "ShutdownPlugin", object)  # type: ignore[attr-defined]  # noqa: E501
TemplatePluginBase: type[Any] = getattr(octoprint.plugin, "TemplatePlugin", object)  # type: ignore[attr-defined]  # noqa: E501
SettingsPluginBase: type[Any] = getattr(octoprint.plugin, "SettingsPlugin", object)  # type: ignore[attr-defined]  # noqa: E501
AssetPluginBase: type[Any] = getattr(octoprint.plugin, "AssetPlugin", object)  # type: ignore[attr-defined]  # noqa: E501
EventHandlerPluginBase: type[Any] = getattr(
    octoprint.plugin, "EventHandlerPlugin", object
)  # type: ignore[attr-defined]
SimpleApiPluginBase: type[Any] = getattr(octoprint.plugin, "SimpleApiPlugin", object)  # type: ignore[attr-defined]  # noqa: E501
PrinterCallbackBase: type[Any] = getattr(octoprint_printer, "PrinterCallback", object)  # type: ignore[attr-defined]  # noqa: E501

try:
    from flask import jsonify  # type: ignore
except ModuleNotFoundError:  # pragma: no cover

    def jsonify(*_args: Any, **_kwargs: Any) -> Any:
        """Fallback that signals Flask is required when API serialization is used."""
        raise RuntimeError("Flask is required to use the plugin's API endpoints")


try:
    from flask_babel import gettext  # type: ignore
except ModuleNotFoundError:  # pragma: no cover

    def gettext(message: str) -> str:
        """Fallback translation passthrough when Flask-Babel is unavailable."""
        return message


from .countdown import Countdown
from .mqtt_publisher import MqttPublisher
from .mqttcore import defaultInstanceName, lwtTopic

try:
    from . import calculator  # type: ignore
except ImportError as e:  # pragma: no cover
    # Calculator module is required for ETA calculation. Log error if missing.
    import logging

    logging.getLogger("octoprint_temp_eta").error("Calculator module missing: %s", e)
    raise


@runtime_checkable
class LoggerLike(Protocol):
    """Logging interface required by the plugin."""

    def debug(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log a debug message."""
        ...

    def info(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log an info message."""
        ...

    def error(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log an error message."""
        ...

    def warning(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """Log a warning message."""
        ...


@runtime_checkable
class SettingsLike(Protocol):
    """Settings interface required by the plugin."""

    def get_boolean(self, path: Sequence[str]) -> bool:
        """Return the setting at ``path`` as a boolean."""
        ...

    def get_float(self, path: Sequence[str]) -> float:
        """Return the setting at ``path`` as a float."""
        ...

    def get_int(self, path: Sequence[str]) -> int:
        """Return the setting at ``path`` as an integer."""
        ...

    def get(self, path: Sequence[str]) -> Any:
        """Return the setting at ``path``."""
        ...

    def global_get(self, path: Sequence[str]) -> Any:
        """Return the global OctoPrint setting at ``path``."""
        ...

    def set(self, path: Sequence[str], value: Any) -> None:
        """Set the setting at ``path`` to ``value``."""
        ...

    def save(self) -> None:
        """Persist the settings."""
        ...


@runtime_checkable
class PluginManagerLike(Protocol):
    """Plugin manager interface required by the plugin."""

    def send_plugin_message(self, identifier: str, payload: dict[str, Any]) -> None:
        """Send a plugin message with ``payload`` to the frontend."""
        ...


@runtime_checkable
class PrinterProfileManagerLike(Protocol):
    """Printer profile manager interface required by the plugin."""

    def get_current_or_default(self) -> dict[str, Any]:
        """Return the current printer profile, or the default one."""
        ...


@runtime_checkable
class PrinterLike(Protocol):
    """Printer interface required by the plugin."""

    def register_callback(self, callback: Any) -> None:
        """Register a printer callback."""
        ...

    def is_printing(self) -> bool:
        """Return whether the printer is printing."""
        ...

    def is_paused(self) -> bool:
        """Return whether the print is paused."""
        ...

    def get_state_id(self) -> str:
        """Return the printer's state identifier."""
        ...


class TempETAPlugin(
    PrinterCallbackBase,
    StartupPluginBase,
    ShutdownPluginBase,
    TemplatePluginBase,
    SettingsPluginBase,
    AssetPluginBase,
    EventHandlerPluginBase,
    SimpleApiPluginBase,
):
    """Main plugin implementation for Temperature ETA.

    Implements OctoPrint Issue #469: Show estimated time remaining
    for printer heating (bed, hotend, chamber).
    """

    # OctoPrint injects these attributes at runtime. Define them explicitly so
    # static type checkers (Pylance/Pyright) don't treat them as Optional/None.
    _logger: LoggerLike
    _settings: SettingsLike
    _printer: PrinterLike
    _printer_profile_manager: PrinterProfileManagerLike
    _plugin_manager: PluginManagerLike
    _identifier: str
    _plugin_version: str

    def __init__(self):
        """Initialize plugin with temperature history tracking."""
        super().__init__()
        self._lock = threading.Lock()
        # Serializes profile-switch sequences against each other. Acquired
        # around the persist -> id-swap -> history-replace flow performed
        # inside the switch handler so two concurrent switches (and the
        # switch's own internal persist step) cannot interleave. Persists
        # triggered elsewhere are not serialized by this lock.
        self._profile_switch_lock = threading.Lock()

        self._debug_logging_enabled = False
        self._last_debug_log_time = 0.0
        self._last_heater_support_decision = {}
        self._heater_supported_cache: dict[str, bool] = {}

        # MQTT publisher (created in initialize(); delegates publishing to
        # the OctoPrint-MQTT plugin)
        self._mqtt_publisher: MqttPublisher | None = None

        # Number of temperature samples to keep per heater.
        # This is configurable via settings (history_size). We cache the active
        # value here for fast access in the 2Hz callback.
        self._default_history_size = 60
        self._history_maxlen = self._default_history_size

        # Persist history per printer profile (file per profile id).
        # Note: ETA uses only the most recent seconds of history, so we keep
        # persistence bounded by both maxlen and a max-age filter on load.
        self._active_profile_id: str | None = None
        # Persistence backoff to reduce SD card wear in long-running phases
        # where the target is never reached.
        # Backoff sequence after phase reset: 30s -> 60s -> 120s -> 240s -> 300s (cap).
        self._persist_backoff_reset_s = 30.0
        self._persist_backoff_initial_s = 60.0
        self._persist_backoff_max_s = 300.0
        self._persist_backoff_current_s = self._persist_backoff_initial_s
        self._next_persist_time = 0.0
        self._persist_phase_active = False
        # Guards the persist-backoff triplet (_persist_phase_active,
        # _persist_backoff_current_s, _next_persist_time) which is mutated from
        # the temperature callback, profile switches, and disconnect events.
        # Dedicated lock (not self._lock) so these short sections never nest
        # with the history lock taken by _persist_current_profile_history.
        self._persist_state_lock = threading.Lock()
        self._last_persist_size_warning_time = 0.0
        self._persist_max_json_bytes = 256 * 1024
        self._persist_max_age_seconds = calculator.MAX_FIT_WINDOW_S
        self._history_dirty = False
        # Monotonic counter bumped whenever new history data is recorded.
        # A persist captures this under the lock and only clears the dirty
        # flag if it is unchanged after the write (no concurrent update).
        self._history_dirty_epoch = 0

        self._temp_history = {
            "bed": deque(maxlen=self._history_maxlen),
            "tool0": deque(maxlen=self._history_maxlen),
            "chamber": deque(maxlen=self._history_maxlen),
        }

        # Cooldown history (target==0). Kept separate from heating history so
        # the heat-up ETA fit doesn't get polluted by cooldown samples.
        self._cooldown_history = {
            "bed": deque(maxlen=self._history_maxlen),
            "tool0": deque(maxlen=self._history_maxlen),
            "chamber": deque(maxlen=self._history_maxlen),
        }

        # Ambient baseline per heater for ambient-mode cooldown.
        # If the user doesn't provide an ambient temperature, we rely on the
        # lowest temperature observed while the heater target is OFF (within a
        # reasonable range) as a proxy for ambient.
        self._cooldown_ambient_baseline: dict[str, float | None] = {
            "bed": None,
            "tool0": None,
            "chamber": None,
        }
        self._last_update_time = 0.0

        # Cache hot-path settings values for fast access in the ~2Hz callback.
        # Refreshed on startup and on settings save.
        self._threshold_start_c = 5.0
        self._update_interval_s = 1.0
        self._last_runtime_cache_refresh_time = 0.0

        # Track last seen target per heater so we can detect transitions like
        # heating -> off (cooldown start).
        self._last_target_by_heater: dict[str, float] = {}

        # Heaters whose countdown is running, on the way up and on the way down.
        self._countdowns: dict[str, Countdown] = {}
        self._cooldown_countdowns: dict[str, Countdown] = {}

        # When enabled, suppress ETA updates while a print job is active.
        # This keeps the UI focused on the pre-print heat-up phase.
        self._suppressing_due_to_print = False
        # Guards _suppressing_due_to_print so the one-shot frontend clear is
        # not triggered twice by concurrent temperature callbacks and events.
        self._suppress_lock = threading.Lock()

        self._last_settings_snapshot_log_time = 0.0

    def _debug_log_settings_snapshot(self, now: float) -> None:
        """Throttled debug log of key plugin settings.

        This helps diagnose cases where frontend features appear disabled due to
        settings reload timing or mismatched config.
        """
        if not self._debug_logging_enabled:
            return
        if (now - self._last_settings_snapshot_log_time) < 60.0:
            return
        self._last_settings_snapshot_log_time = now

        try:
            enabled = bool(self._settings.get_boolean(["enabled"]))
            heating_enabled = bool(self._settings.get_boolean(["enable_heating_eta"]))
            show_hist = bool(self._settings.get_boolean(["show_historical_graph"]))
            show_sidebar = bool(self._settings.get_boolean(["show_in_sidebar"]))
            show_tab = bool(self._settings.get_boolean(["show_in_tab"]))
            show_navbar = bool(self._settings.get_boolean(["show_in_navbar"]))
            cooldown_enabled = bool(self._settings.get_boolean(["enable_cooldown_eta"]))
            cooldown_mode = str(self._settings.get(["cooldown_mode"]) or "")
        except (AttributeError, RuntimeError, TypeError, ValueError) as e:
            self._logger.error("Failed to snapshot settings: %s", e)
            return

        self._debug_log(
            "Settings snapshot enabled=%s heating=%s show_hist=%s show_tab=%s "
            "show_sidebar=%s show_navbar=%s cooldown=%s mode=%s",
            str(enabled),
            str(heating_enabled),
            str(show_hist),
            str(show_tab),
            str(show_sidebar),
            str(show_navbar),
            str(cooldown_enabled),
            str(cooldown_mode),
        )

    def _suppress_while_printing_enabled(self) -> bool:
        """Return whether ETA display should be suppressed during active prints."""
        if not getattr(self, "_settings", None):
            return True
        try:
            return bool(self._settings.get_boolean(["suppress_while_printing"]))
        except (AttributeError, RuntimeError, TypeError, ValueError) as e:
            self._logger.warning("Failed to read 'suppress_while_printing': %s", e)
            return True

    def _is_print_job_active(self) -> bool:
        """Return True if OctoPrint considers a print job active.

        We treat paused/pausing/resuming as active as well.
        """
        printer = getattr(self, "_printer", None)
        if printer is None:
            return False

        # Check print job state with robust error handling and logging
        try:
            if hasattr(printer, "is_printing") and printer.is_printing():
                return True
        except (AttributeError, RuntimeError, TypeError, ValueError) as e:
            self._logger.debug("printer.is_printing() check failed: %s", e)

        try:
            if hasattr(printer, "is_paused") and printer.is_paused():
                return True
        except (AttributeError, RuntimeError, TypeError, ValueError) as e:
            self._logger.debug("printer.is_paused() check failed: %s", e)

        try:
            if hasattr(printer, "get_state_id"):
                state_id = printer.get_state_id()
                return state_id in ("PRINTING", "PAUSED", "PAUSING", "RESUMING")
        except (AttributeError, RuntimeError, TypeError, ValueError) as e:
            self._logger.debug("printer.get_state_id() check failed: %s", e)

        return False

    def _refresh_debug_logging_flag(self) -> None:
        """Refresh debug logging flag from settings."""
        if not getattr(self, "_settings", None):
            self._debug_logging_enabled = False
            return
        try:
            self._debug_logging_enabled = bool(
                self._settings.get_boolean(["debug_logging"])
            )
        except (AttributeError, RuntimeError, TypeError, ValueError):
            self._debug_logging_enabled = False

    def _debug_log(self, message: str, *args: Any) -> None:
        """Log debug information when enabled (info-level for visibility)."""
        if not self._debug_logging_enabled:
            return
        try:
            self._logger.info("[debug] " + message, *args)
        except (RuntimeError, TypeError, ValueError):
            # Never fail the callback/logging due to formatting issues.
            pass

    def _debug_log_throttled(
        self, now: float, interval: float, message: str, *args: Any
    ) -> None:
        """Throttled debug logging to avoid flooding the log."""
        if not self._debug_logging_enabled:
            return
        if (now - self._last_debug_log_time) < interval:
            return
        self._last_debug_log_time = now
        self._debug_log(message, *args)

    def on_after_startup(self):
        """Called after OctoPrint startup, register for temperature updates."""
        self._logger.info("Temperature ETA Plugin started")
        self._printer.register_callback(self)

        self._refresh_debug_logging_flag()
        self._debug_log("Debug logging enabled")

        self._refresh_runtime_caches()

        # Apply configured history size now that settings are available.
        self._set_history_maxlen(self._read_history_maxlen_setting())

        # Load persisted history for the active printer profile.
        self._switch_active_profile_if_needed(force=True)

        # The settings migration ran after initialize(); apply its result.
        self._configure_mqtt_publisher()

    def initialize(self) -> None:
        """Set up MQTT publishing via the OctoPrint-MQTT plugin helper.

        Subscribed here: OctoPrint-MQTT connects later and subscribes then.
        """
        self._mqtt_publisher = MqttPublisher(
            self._logger, plugin_version=str(getattr(self, "_plugin_version", ""))
        )
        self._configure_mqtt_publisher()
        self._mqtt_publisher.initialize(
            self._plugin_manager,
            lwt=lwtTopic(self._settings.global_get),
            heaters=self._get_discovery_heaters,
        )
        self._mqtt_publisher.start_timer()

    def on_shutdown(self) -> None:
        """Mark the instance offline on the broker."""
        publisher = self._mqtt_publisher
        if publisher is not None:
            publisher.shutdown()

    def get_sorting_key(self, context: str | None = None) -> int | None:
        """Shut down before OctoPrint-MQTT disconnects, so offline still goes out."""
        if context == "ShutdownPlugin.on_shutdown":
            return 1
        return None

    def _mqtt_instance(self) -> tuple[str, bool]:
        """The MQTT instance name and whether topics carry it.

        Until the settings migration stored them (it runs after initialize()),
        they are derived the way the migration will.
        """
        name = self._settings.get(["mqtt_instance_name"])
        if name is not None:
            return str(name).strip(), bool(
                self._settings.get_boolean(["mqtt_append_instance"])
            )
        return self._legacy_mqtt_instance(self._settings.get(["_config_version"]))

    def _legacy_mqtt_instance(self, version: int | None) -> tuple[str, bool]:
        """Instance name and switch from the settings before version 3.

        Up to then the topic carried the appearance name or a custom
        identifier, or nothing; keeping that keeps topics and entity ids.
        """
        use_appearance = self._settings.get(["mqtt_use_appearance_name"])
        custom = str(self._settings.get(["mqtt_custom_identifier"]) or "").strip()
        appearance = self._get_appearance_name()
        if version is None and use_appearance is None and not custom:
            # A new installation: the instance title, else the host name.
            return defaultInstanceName(appearance), True
        if use_appearance is not False and appearance:
            return appearance, True
        if custom:
            return custom, True
        return "", False

    def _configure_mqtt_publisher(self) -> None:
        """Configure the MQTT publisher with current settings."""
        if self._mqtt_publisher is None:
            return

        instance_name, append_instance = self._mqtt_instance()
        mqtt_settings = {
            "mqtt_enabled": self._settings.get_boolean(["mqtt_enabled"]),
            "mqtt_base_topic": self._settings.get(["mqtt_base_topic"]),
            "mqtt_instance_name": instance_name,
            "mqtt_append_instance": append_instance,
            "mqtt_qos": self._settings.get_int(["mqtt_qos"]),
            "mqtt_retain": self._settings.get_boolean(["mqtt_retain"]),
            "mqtt_publish_interval": self._settings.get_float(["mqtt_publish_interval"]),
            "mqtt_discovery_enabled": self._settings.get_boolean(
                ["mqtt_discovery_enabled"]
            ),
            "mqtt_discovery_prefix": self._settings.get(["mqtt_discovery_prefix"]),
        }

        self._mqtt_publisher.configure(mqtt_settings)

    def _get_discovery_heaters(self) -> list[str]:
        """Determine heater names for Home Assistant discovery.

        Derived from the active printer profile: one entry per extruder tool,
        plus bed and chamber when the profile declares them heated.
        """
        heaters: list[str] = []
        profile: dict[str, Any] = {}
        profile_manager = getattr(self, "_printer_profile_manager", None)
        if profile_manager is not None:
            try:
                profile = profile_manager.get_current_or_default() or {}
            except _EXPECTED_ERRORS:
                profile = {}

        extruder = profile.get("extruder") or {}
        try:
            tool_count = int(extruder.get("count", 1))
        except (TypeError, ValueError):
            tool_count = 1
        heaters.extend(f"tool{index}" for index in range(max(tool_count, 1)))

        if profile.get("heatedBed", True):
            heaters.append("bed")
        if profile.get("heatedChamber", False):
            heaters.append("chamber")

        return heaters

    def _refresh_runtime_caches(self) -> None:
        """Refresh cached settings values used in hot paths."""
        if not getattr(self, "_settings", None):
            return

        try:
            v = float(self._settings.get_float(["threshold_start"]))
            if math.isfinite(v) and v > 0:
                self._threshold_start_c = v
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass

        try:
            v = float(self._settings.get_float(["update_interval"]))
            # Allow 0.0 as a special case meaning "update on every callback".
            if math.isfinite(v) and v >= 0:
                self._update_interval_s = v
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass

        # Persistence tuning (advanced settings; safe defaults apply).
        # These values are not exposed in the UI, but can be configured via config.yaml.
        try:
            v = float(self._settings.get_float(["persist_backoff_reset_s"]))
            if math.isfinite(v) and 1.0 <= v <= 600.0:
                self._persist_backoff_reset_s = v
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass

        try:
            v = float(self._settings.get_float(["persist_backoff_initial_s"]))
            if math.isfinite(v) and 1.0 <= v <= 600.0:
                self._persist_backoff_initial_s = v
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass

        try:
            v = float(self._settings.get_float(["persist_backoff_max_s"]))
            if math.isfinite(v) and 10.0 <= v <= 3600.0:
                self._persist_backoff_max_s = v
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass

        # Ensure ordering and keep current interval within bounds. (The reset
        # interval is allowed to be shorter than the initial interval.)
        self._persist_backoff_max_s = max(
            self._persist_backoff_max_s,
            self._persist_backoff_initial_s,
        )
        self._persist_backoff_current_s = max(
            1.0,
            min(
                float(self._persist_backoff_current_s),
                float(self._persist_backoff_max_s),
            ),
        )

        try:
            v = int(self._settings.get_int(["persist_max_json_bytes"]))
            if 16 * 1024 <= v <= 10 * 1024 * 1024:
                self._persist_max_json_bytes = v
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass

    def _reset_persist_backoff(self, now: float, reason: str) -> None:
        """Reset persistence backoff schedule.

        Args:
            now (float): Current epoch time.
            reason (str): Debug reason for reset.
        """
        with self._persist_state_lock:
            self._persist_phase_active = False
            self._persist_backoff_current_s = float(self._persist_backoff_reset_s)
            self._next_persist_time = float(now) + float(self._persist_backoff_current_s)
            current_s = float(self._persist_backoff_current_s)
        self._debug_log_throttled(
            now,
            10.0,
            "Persist backoff reset reason=%s next_in=%.1fs",
            str(reason),
            current_s,
        )

    def _enter_persist_phase(self, now: float, reason: str) -> None:
        """Enter an active heating phase for persistence backoff.

        In an active heating phase we use the backoff sequence starting at
        persist_backoff_initial_s.
        """
        with self._persist_state_lock:
            self._persist_phase_active = True
            self._persist_backoff_current_s = float(self._persist_backoff_initial_s)
            self._next_persist_time = float(now) + float(self._persist_backoff_current_s)
            current_s = float(self._persist_backoff_current_s)
        self._debug_log_throttled(
            now,
            10.0,
            "Persist phase enter reason=%s next_in=%.1fs",
            str(reason),
            current_s,
        )

    def _get_current_profile_id(self) -> str:
        """Return current printer profile id or a stable fallback."""
        try:
            profile = self._printer_profile_manager.get_current_or_default()
            if isinstance(profile, dict):
                profile_id = profile.get("id")
                if profile_id:
                    return str(profile_id)
        except _EXPECTED_ERRORS:
            pass
        return "default"

    def _get_profile_history_path(self, profile_id: str) -> Path:
        """Return the history file path for a given profile id."""
        safe = re.sub(r"[^a-zA-Z0-9_.-]+", "_", profile_id or "default")
        folder = Path(self.get_plugin_data_folder())
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"history_{safe}.json"

    def _reset_profile_history(self, profile_id: str) -> bool:
        """Delete persisted history for a profile and clear in-memory/UI state.

        Args:
            profile_id (str): Printer profile id.

        Returns:
            bool: True if a file was deleted, False if nothing was deleted.
        """
        deleted = False
        try:
            path = self._get_profile_history_path(profile_id)
            if path.exists():
                path.unlink()
                deleted = True
        except _EXPECTED_ERRORS:
            self._logger.debug(
                "Failed to delete history file for profile '%s'",
                str(profile_id),
                exc_info=True,
            )

        with self._lock:
            heaters = list(self._temp_history.keys())
            for h in heaters:
                self._temp_history[h].clear()
            self._countdowns.clear()
            self._history_dirty = False

        self._send_clear_messages(heaters)
        self._send_history_reset_message(
            reason="profile_history_reset",
            profile_id=profile_id,
        )
        return deleted

    def _reset_all_profile_histories(self) -> int:
        """Delete all persisted per-profile history files for this plugin.

        Returns:
            int: Number of history files deleted.
        """
        folder = Path(self.get_plugin_data_folder())
        deleted_count = 0

        try:
            folder.mkdir(parents=True, exist_ok=True)
            for path in folder.glob("history_*.json"):
                try:
                    if path.is_file():
                        path.unlink()
                        deleted_count += 1
                except _EXPECTED_ERRORS:
                    self._logger.debug(
                        "Failed to delete history file '%s'", str(path), exc_info=True
                    )
        except _EXPECTED_ERRORS:
            self._logger.debug(
                "Failed to enumerate history files in '%s'", str(folder), exc_info=True
            )

        with self._lock:
            heaters = list(self._temp_history.keys())
            for h in heaters:
                self._temp_history[h].clear()
            self._countdowns.clear()
            self._history_dirty = False

        self._send_clear_messages(heaters)
        self._send_history_reset_message(reason="all_profile_histories_reset")
        return deleted_count

    def _reset_user_settings_to_defaults(self) -> None:
        """Reset user-editable plugin settings to their default values.

        This intentionally does not touch persisted history files. Those are handled
        by the dedicated history reset button/command.
        """
        if not getattr(self, "_settings", None):
            return

        defaults = self.get_settings_defaults()
        keys = (
            "enabled",
            "suppress_while_printing",
            "show_in_sidebar",
            "show_in_navbar",
            "show_in_tab",
            "temp_display",
            "threshold_start",
            "threshold_unit",
            "algorithm",
            "update_interval",
            "history_size",
            "debug_logging",
        )

        for key in keys:
            if key in defaults:
                self._settings.set([key], defaults[key])

        try:
            self._settings.save()
        except _EXPECTED_ERRORS:
            # Best-effort: UI should still refresh, and errors are logged by OctoPrint.
            pass

        # Apply settings that affect cached runtime state.
        self._refresh_debug_logging_flag()
        self._refresh_runtime_caches()
        self._set_history_maxlen(self._read_history_maxlen_setting())

    def _load_profile_history(self, profile_id: str) -> dict[str, deque]:
        """Load persisted history for a profile id.

        Returns a dict mapping heater name to a deque with current maxlen.
        """
        path = self._get_profile_history_path(profile_id)
        if not path.exists():
            return {}

        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except _EXPECTED_ERRORS:
            self._logger.debug(
                "Failed to read history file for profile '%s'",
                profile_id,
                exc_info=True,
            )
            return {}

        samples = payload.get("samples") if isinstance(payload, dict) else None
        if not isinstance(samples, dict):
            return {}

        now = time.time()
        min_ts = now - self._persist_max_age_seconds

        loaded: dict[str, deque] = {}
        for heater, points in samples.items():
            if not isinstance(heater, str) or not isinstance(points, list):
                continue

            cleaned = []
            for p in points:
                if not (isinstance(p, (list, tuple)) and len(p) >= 3):
                    continue
                try:
                    ts = float(p[0])
                    actual = float(p[1])
                    target = float(p[2])
                except _EXPECTED_ERRORS:
                    continue

                if ts < min_ts or ts > now + 5:
                    continue
                cleaned.append((ts, actual, target))

            if cleaned:
                loaded[heater] = deque(
                    cleaned[-self._history_maxlen :], maxlen=self._history_maxlen
                )

        return loaded

    def _persist_current_profile_history(self) -> None:
        """Persist current in-memory history to the active profile's file."""
        with self._lock:
            profile_id = getattr(self, "_active_profile_id", None)
            if not profile_id:
                return
            if not self._history_dirty:
                return
            # Snapshot the history and the dirty epoch atomically. Any sample
            # appended after this point increments _history_dirty_epoch, so we
            # can detect a concurrent update and avoid clearing its dirty signal.
            dirty_epoch = self._history_dirty_epoch
            samples = {
                heater: [[ts, actual, target] for (ts, actual, target) in history]
                for heater, history in self._temp_history.items()
            }
        try:
            path = self._get_profile_history_path(profile_id)

            total_samples = sum(len(v) for v in samples.values())
            if total_samples <= 0:
                return

            payload = {
                "version": 1,
                "saved_at": time.time(),
                "profile_id": profile_id,
                "history_size": self._history_maxlen,
                "samples": samples,
            }

            # Serialize first so we can enforce a hard size cap.
            # This is a safety net; primary size bounding happens via maxlen.
            json_text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            json_bytes = json_text.encode("utf-8")

            max_bytes = int(getattr(self, "_persist_max_json_bytes", 256 * 1024))
            if 0 < max_bytes < len(json_bytes):
                now = time.time()
                # Throttle warnings to avoid log spam in pathological cases.
                if (
                    now - float(getattr(self, "_last_persist_size_warning_time", 0.0))
                ) >= 300.0:
                    self._last_persist_size_warning_time = now
                    self._logger.warning(
                        "Persisted history JSON exceeds cap (%d > %d bytes); trimming "
                        "history",
                        len(json_bytes),
                        int(max_bytes),
                    )

                # Aggressively trim older samples while keeping most recent data for ETA.
                # Limit to a few iterations to keep this bounded.
                for _ in range(5):
                    trimmed_any = False
                    for heater, points in list(samples.items()):
                        if not isinstance(points, list) or len(points) <= 2:
                            continue
                        # Keep at least 2 points, otherwise ETA cannot work reliably.
                        keep = max(2, int(len(points) * 0.5))
                        if keep < len(points):
                            samples[heater] = points[-keep:]
                            trimmed_any = True

                    if not trimmed_any:
                        break

                    payload["samples"] = samples
                    json_text = json.dumps(
                        payload, ensure_ascii=False, separators=(",", ":")
                    )
                    json_bytes = json_text.encode("utf-8")
                    if len(json_bytes) <= max_bytes:
                        break

            # Atomic write: write to tmp file in same directory and replace.
            tmp_path = path.with_name(path.name + ".tmp")
            try:
                tmp_path.write_bytes(json_bytes)
                tmp_path.replace(path)
            finally:
                # Best-effort cleanup if something went wrong before replace.
                try:
                    if tmp_path.exists():
                        tmp_path.unlink()
                except _EXPECTED_ERRORS:
                    pass

            # Only clear the dirty flag if no new sample landed during the
            # write. If the epoch advanced, a concurrent callback recorded data
            # not in this snapshot; leave the flag set so it persists next time.
            with self._lock:
                if self._history_dirty_epoch == dirty_epoch:
                    self._history_dirty = False
            self._debug_log(
                "Persisted history profile=%s samples=%d path=%s",
                profile_id,
                total_samples,
                str(path),
            )
        except _EXPECTED_ERRORS:
            self._logger.debug(
                "Failed to persist history for profile '%s'",
                str(profile_id),
                exc_info=True,
            )

    def _maybe_persist_history(self, now: float) -> None:
        """Persist history using backoff to reduce disk wear."""
        # Lock-free fast path: a missed True only defers the persist by one
        # callback cycle. The authoritative dirty check (and flag clear) is
        # performed under self._lock inside _persist_current_profile_history.
        if not self._history_dirty:
            return

        with self._persist_state_lock:
            # If we never scheduled a persist (startup), do it with current interval.
            if float(getattr(self, "_next_persist_time", 0.0)) <= 0.0:
                self._next_persist_time = float(now) + float(
                    self._persist_backoff_current_s
                )

            if float(now) < float(self._next_persist_time):
                return

        # Persist outside the backoff lock: _persist_current_profile_history
        # acquires self._lock, and the two locks must never nest.
        self._persist_current_profile_history()

        with self._persist_state_lock:
            # Increase interval (backoff) for ongoing phases.
            current = float(
                getattr(
                    self,
                    "_persist_backoff_current_s",
                    self._persist_backoff_initial_s,
                )
            )
            initial = float(getattr(self, "_persist_backoff_initial_s", 60.0))
            maximum = float(getattr(self, "_persist_backoff_max_s", 300.0))

            if current < initial:
                current = initial
            else:
                current = min(current * 2.0, maximum)

            self._persist_backoff_current_s = current
            self._persist_phase_active = True
            self._next_persist_time = float(now) + float(current)

    def _switch_active_profile_if_needed(self, force: bool = False) -> None:
        """Persist + swap history when active printer profile changes."""
        # Serialize the entire persist -> id-swap -> history-replace sequence.
        # Without this, a concurrent persist could pair a stale profile_id with
        # post-switch in-memory history (or vice versa), writing one profile's
        # samples into another profile's file.
        with self._profile_switch_lock:
            profile_id = self._get_current_profile_id()
            if not force and profile_id == self._active_profile_id:
                return

            old_profile_id = self._active_profile_id

            with self._lock:
                old_heaters = list(self._temp_history.keys())

            if self._active_profile_id is not None:
                self._persist_current_profile_history()

            # Reset persistence scheduling on profile switch so a new profile
            # does not inherit a long next-persist delay from the previous one.
            with self._persist_state_lock:
                self._persist_phase_active = False
                self._persist_backoff_current_s = float(self._persist_backoff_initial_s)
                self._next_persist_time = 0.0
            # On startup we restore persisted history for the active profile.
            # On runtime profile switches we intentionally start with an empty
            # history so the ETA uses only live samples from the new profile.
            loaded = self._load_profile_history(profile_id) if force else {}
            self._debug_log(
                "Profile switch %s -> %s (force=%s, restore_persisted=%s)",
                str(old_profile_id),
                str(profile_id),
                str(force),
                str(force),
            )

            if self._debug_logging_enabled:
                try:
                    profile = self._printer_profile_manager.get_current_or_default()
                    if isinstance(profile, dict):
                        profile_name = profile.get("name", "unknown")
                        heated_bed = bool(profile.get("heatedBed", False))
                        heated_chamber = bool(profile.get("heatedChamber", False))
                        extruder_data = (
                            profile.get("extruder", {})
                            if isinstance(profile.get("extruder", {}), dict)
                            else {}
                        )
                        extruder_count = int(extruder_data.get("count", 0) or 0)
                        self._debug_log(
                            "Profile summary id=%s name=%s extruders=%d heatedBed=%s "
                            "heatedChamber=%s",
                            str(profile_id),
                            str(profile_name),
                            extruder_count,
                            str(heated_bed),
                            str(heated_chamber),
                        )
                except _EXPECTED_ERRORS:
                    self._debug_log("Profile summary unavailable id=%s", str(profile_id))

            with self._lock:
                # Swap the active profile id and replace history atomically so a
                # concurrent persist always sees a consistent (id, history) pair.
                # IMPORTANT: Do not carry over samples from the previous profile.
                # Start strictly from what's persisted for this profile (or empty).
                self._active_profile_id = profile_id
                new_history: dict[str, deque] = {}
                for heater, history in loaded.items():
                    new_history[heater] = deque(history, maxlen=self._history_maxlen)

                self._temp_history = new_history
                self._countdowns.clear()
                # Loaded state is considered clean until we append new samples.
                self._history_dirty = False
                self._history_dirty_epoch += 1

            if not force:
                self._debug_log(
                    "Cleared live (RAM) history for new profile=%s", str(profile_id)
                )

            # Reset cached heater support decisions for the new profile.
            self._last_heater_support_decision = {}
            self._heater_supported_cache = {}

            # Clear any stale UI values that might linger across profile switches.
            self._send_clear_messages(old_heaters)
            # Clear frontend-only state like the historical graph buffer.
            self._send_history_reset_message(
                reason="profile_switch",
                old_profile_id=old_profile_id,
                profile_id=profile_id,
            )

    def _read_history_maxlen_setting(self) -> int:
        """Read and sanitize history size setting.

        Returns:
            int: Max number of samples to keep per heater.
        """
        if not getattr(self, "_settings", None):
            return self._default_history_size

        try:
            value = int(self._settings.get_int(["history_size"]))
        except _EXPECTED_ERRORS:
            value = self._default_history_size

        # UI constrains to 10..300; keep backend aligned.
        return max(10, min(300, value))

    def _set_history_maxlen(self, maxlen: int) -> None:
        """Update internal history queues to a new maxlen.

        Rebuilds existing queues to apply the new maxlen and trims old samples if
        needed. Must be fast and thread-safe.

        Args:
            maxlen (int): New maximum length for all heater histories.
        """
        if maxlen <= 0:
            maxlen = self._default_history_size

        with self._lock:
            if maxlen == self._history_maxlen:
                return

            self._history_maxlen = maxlen

            self._debug_log("Updated history_size maxlen=%d", self._history_maxlen)

            for heater, history in self._temp_history.items():
                new_history = deque(history, maxlen=maxlen)
                self._temp_history[heater] = new_history

            # Persist trimmed/expanded histories.
            self._history_dirty = True
            self._history_dirty_epoch += 1

    def _is_heater_supported(self, heater_name):
        """Check if heater is part of the active printer profile.

        Only show heaters that are actually configured in the active printer profile.

        Args:
            heater_name (str): Name of heater (tool0, tool1, bed, chamber)

        Returns:
            bool: True if heater is supported by current profile
        """

        heater_key = str(heater_name)
        cached = self._heater_supported_cache.get(heater_key)
        if cached is not None:
            return bool(cached)

        def _log_support_if_changed(supported: bool, details: str) -> None:
            if not self._debug_logging_enabled:
                return
            prev = self._last_heater_support_decision.get(heater_key)
            if prev is None or bool(prev) != bool(supported):
                self._last_heater_support_decision[heater_key] = bool(supported)
                self._debug_log(
                    "Heater support heater=%s supported=%s %s",
                    str(heater_name),
                    str(bool(supported)),
                    details,
                )

        try:
            profile = self._printer_profile_manager.get_current_or_default()
            if not isinstance(profile, dict) or not profile:
                _log_support_if_changed(False, "(no profile)")
                self._heater_supported_cache[heater_key] = False
                return False

            profile_name = profile.get("name", "unknown")
            heated_bed = bool(profile.get("heatedBed", False))
            heated_chamber = bool(profile.get("heatedChamber", False))
            extruder_data = (
                profile.get("extruder", {})
                if isinstance(profile.get("extruder", {}), dict)
                else {}
            )
            extruder_count = int(extruder_data.get("count", 0) or 0)

            if heater_name == "bed":
                supported = heated_bed
                _log_support_if_changed(
                    supported, f"profile={profile_name} heatedBed={heated_bed}"
                )
                self._heater_supported_cache[heater_key] = bool(supported)
                return supported

            if heater_name == "chamber":
                supported = heated_chamber
                _log_support_if_changed(
                    supported, f"profile={profile_name} heatedChamber={heated_chamber}"
                )
                self._heater_supported_cache[heater_key] = bool(supported)
                return supported

            if isinstance(heater_name, str) and heater_name.startswith("tool"):
                try:
                    tool_idx = int(heater_name.replace("tool", ""))
                except (ValueError, TypeError):
                    _log_support_if_changed(
                        False, f"profile={profile_name} invalid_tool_index"
                    )
                    self._heater_supported_cache[heater_key] = False
                    return False

                supported = tool_idx < extruder_count
                _log_support_if_changed(
                    supported,
                    f"profile={profile_name} tool_idx={tool_idx} "
                    f"extruder_count={extruder_count}",
                )
                self._heater_supported_cache[heater_key] = bool(supported)
                return supported

            _log_support_if_changed(False, f"profile={profile_name} unknown_heater")
            self._heater_supported_cache[heater_key] = False
            return False
        except _EXPECTED_ERRORS:
            if self._debug_logging_enabled:
                self._debug_log("Heater support error heater=%s", str(heater_name))
            self._heater_supported_cache[heater_key] = False
            return False

    def on_printer_add_temperature(self, data):
        """Called when new temperature data is available (~2Hz).

        Args:
            data (dict): Temperature data from OctoPrint
                {
                    "bed": {"actual": float, "target": float},
                    "tool0": {"actual": float, "target": float},
                    ...
                }
        """
        if not self._settings.get_boolean(["enabled"]):
            return

        # Ensure we are tracking the right profile's history.
        self._switch_active_profile_if_needed()

        # If enabled, suppress ETA completely while OctoPrint considers a print job
        # active.
        if self._suppress_while_printing_enabled() and self._is_print_job_active():
            # Clear once when suppression starts to avoid stale countdowns.
            # Check-and-set under the lock so the one-shot clear cannot be
            # triggered twice by concurrent callbacks/events.
            with self._suppress_lock:
                just_started = not self._suppressing_due_to_print
                self._suppressing_due_to_print = True
            if just_started:
                self._clear_all_heaters_frontend()
            return

        # If we were suppressing but the condition no longer applies (e.g. warm-up resumed
        # or print ended), re-enable.
        with self._suppress_lock:
            self._suppressing_due_to_print = False

        current_time = time.time()

        # Keep cached settings reasonably fresh even if settings change outside
        # of the normal save flow (e.g. tests or edge-case integrations).
        if (current_time - self._last_runtime_cache_refresh_time) >= 5.0:
            self._last_runtime_cache_refresh_time = current_time
            self._refresh_runtime_caches()

        # Periodic settings snapshot for debugging.
        self._debug_log_settings_snapshot(current_time)

        threshold = float(getattr(self, "_threshold_start_c", 5.0))
        update_interval = float(getattr(self, "_update_interval_s", 1.0))
        heating_enabled = self._heating_enabled()
        cooldown_enabled = self._cooldown_enabled()

        # Avoid eager f-string formatting in the hot path.
        try:
            is_logger_debug = bool(self._logger.isEnabledFor(10))  # type: ignore[attr-defined]  # noqa: E501
        except _EXPECTED_ERRORS:
            is_logger_debug = False
        if is_logger_debug:
            heaters_in_data = [k for k, v in data.items() if isinstance(v, Mapping)]
            if heaters_in_data:
                self._logger.debug(
                    "Received temperature data for heaters: %s", heaters_in_data
                )

        # Track whether we are in an active heating phase (at least one countdown
        # is running). This drives persistence backoff scheduling.
        phase_active_now = False
        target_changed_in_active_phase = False

        recorded_count = 0
        recorded_cooldown_count = 0
        heaters_seen = 0
        with self._lock:
            # Protect shared history state (OctoPrint may call callbacks from worker
            # threads).
            for heater, temps in data.items():
                # OctoPrint wraps heater entries in frozendict when
                # devel.useFrozenDictForPrinterState is enabled, which is not a
                # dict subclass; accept any Mapping so ETA still works there.
                if not isinstance(temps, Mapping):
                    continue
                heater_key = str(heater)
                heaters_seen += 1

                # Record samples only while an ETA could be shown.
                target_raw = temps.get("target", 0)
                actual_raw = temps.get("actual")
                if actual_raw is None:
                    continue
                try:
                    actual = float(actual_raw)
                except _EXPECTED_ERRORS:
                    continue

                try:
                    target = float(target_raw or 0)
                except _EXPECTED_ERRORS:
                    # Some firmwares/virtual printer formats may provide a non-numeric
                    # target (e.g. "off"). Treat that as OFF for cooldown tracking.
                    target = 0.0
                    self._debug_log_throttled(
                        current_time,
                        30.0,
                        "Non-numeric target treated as OFF heater=%s target_raw=%r",
                        str(heater),
                        target_raw,
                    )

                prev_target = self._last_target_by_heater.get(str(heater))
                self._last_target_by_heater[heater_key] = float(target)

                if target <= 0:
                    self._countdowns.pop(heater_key, None)
                    # Cooldown tracking (target==0).
                    if cooldown_enabled:
                        if heater_key not in self._cooldown_history:
                            self._cooldown_history[heater_key] = deque(
                                maxlen=self._history_maxlen
                            )

                        # If we just transitioned from heating to OFF, start a fresh
                        # cooldown history so our cooldown fit doesn't include
                        # old OFF samples from before the heat-up phase.
                        if prev_target is not None and prev_target > 0:
                            self._cooldown_history[heater_key].clear()
                            self._cooldown_countdowns.pop(heater_key, None)
                            self._debug_log_throttled(
                                current_time,
                                10.0,
                                "Cooldown start detected, cleared history heater=%s "
                                "prev_target=%.1f actual=%.1f",
                                str(heater),
                                float(prev_target),
                                float(actual),
                            )

                        calculator.append_sample(
                            self._cooldown_history[heater_key], (current_time, actual)
                        )
                        recorded_cooldown_count += 1

                        # Track a baseline ambient temp while OFF.
                        # We only learn baseline values in a sane range to
                        # avoid "ambient" being polluted by still-hot cooldown.
                        if math.isfinite(actual) and actual < 120.0:
                            prev = self._cooldown_ambient_baseline.get(heater_key)
                            if prev is None or actual < prev:
                                self._cooldown_ambient_baseline[heater_key] = actual
                    continue

                if not heating_enabled:
                    continue

                # Avoid recording while holding near target to prevent constant churn.
                if not self._is_counting_down(heater_key, actual, target):
                    continue

                # This heater is actively heating.
                phase_active_now = True
                if (
                    prev_target is not None
                    and math.isfinite(prev_target)
                    and math.isfinite(target)
                    and prev_target > 0.0
                    and target > 0.0
                    and abs(prev_target - target) >= TARGET_CHANGE_C
                ):
                    target_changed_in_active_phase = True

                if heater_key not in self._temp_history:
                    self._temp_history[heater_key] = deque(maxlen=self._history_maxlen)

                history = self._temp_history[heater_key]
                # Switched on again: the previous heat-up and the pause since then say
                # nothing about this one. Without a previous target the plugin has just
                # started, and the samples restored from disk still count.
                if prev_target is not None and prev_target <= 0:
                    history.clear()

                calculator.append_sample(history, (current_time, actual, target))
                self._history_dirty = True
                self._history_dirty_epoch += 1
                recorded_count += 1

        # Avoid flooding logs while idle/holding temperature: log far less often
        # when we didn't record any samples.
        debug_interval = 5.0 if recorded_count > 0 else 60.0
        self._debug_log_throttled(
            current_time,
            debug_interval,
            "Temp callback profile=%s heaters=%d recorded=%d cooldown_recorded=%d "
            "threshold=%.2f",
            str(self._active_profile_id),
            int(heaters_seen),
            recorded_count,
            recorded_cooldown_count,
            float(threshold),
        )

        # Atomic check-and-set of the broadcast/persist cadence gate so two
        # concurrent callbacks cannot both pass and double-broadcast.
        with self._persist_state_lock:
            due = (current_time - self._last_update_time) >= update_interval
            if due:
                self._last_update_time = current_time
            phase_active_prev = self._persist_phase_active

        if due:
            self._calculate_and_broadcast_eta(data)

            # Update persistence phase state based on transitions. Decide using
            # the phase snapshot taken above so the branch is consistent.
            if target_changed_in_active_phase:
                self._enter_persist_phase(current_time, "target_change")
            elif phase_active_prev and (not phase_active_now):
                # Active -> inactive transition: schedule a shorter persist.
                self._reset_persist_backoff(current_time, "phase_end")
            elif (not phase_active_prev) and phase_active_now:
                # Inactive -> active transition: start backoff sequence.
                self._enter_persist_phase(current_time, "phase_start")

            self._maybe_persist_history(current_time)

    def on_printer_send_current_data(self, _data):
        """Stub: Called when current printer data is sent (required by callback
        interface)."""
        return

    def on_printer_add_log(self, _data):
        """Stub: Called when log entry is added (required by callback interface)."""
        return

    def on_printer_add_message(self, _data):
        """Stub: Called when printer message is added (required by callback interface)."""
        return

    def on_event(self, event, _payload):
        """Handle OctoPrint events to keep UI state consistent.

        Clears all ETAs immediately on disconnect or printer errors so the navbar/tab
        do not keep showing stale countdowns.

        Args:
            event (str): OctoPrint event name
            payload (dict): Event payload
        """
        if event in (
            "Disconnected",
            "Error",
            "Shutdown",
        ):  # clear UI on connection loss
            # Persist what we have before clearing.
            self._persist_current_profile_history()
            self._reset_persist_backoff(time.time(), "disconnect_or_error")
            with self._lock:
                heaters = list(self._temp_history.keys())
                for h in heaters:
                    self._temp_history[h].clear()
                self._countdowns.clear()
                self._cooldown_countdowns.clear()

                for h in list(self._cooldown_history.keys()):
                    self._cooldown_history[h].clear()

            self._send_clear_messages(heaters)

        # Reset suppression flag on job lifecycle changes; actual suppression is decided
        # in the temperature callback.
        if event in (
            "PrintStarted",
            "PrintResumed",
            "PrintDone",
            "PrintFailed",
            "PrintCancelled",
        ):
            with self._suppress_lock:
                self._suppressing_due_to_print = False

    def _is_counting_down(self, heater, actual, target):
        """Tell whether the countdown of a heater is running, start or end it.

        The heating threshold only decides when a countdown starts. Once running it
        goes on until the heater arrives, is switched off or gets another target. A
        heater that merely swings around its target so starts no new one.

        Call it with ``self._lock`` held.

        Args:
            heater (str): Heater name (bed, tool0, chamber)
            actual (float): Current temperature
            target (float): Target temperature, above 0

        Returns:
            bool: True while the heater is on its way to the target
        """
        remaining = target - actual
        if remaining <= HOLD_BAND_C:
            self._countdowns.pop(heater, None)
            return False
        running = self._countdowns.get(heater)
        if running is not None and abs(running.target - target) < TARGET_CHANGE_C:
            return True
        if remaining < float(getattr(self, "_threshold_start_c", 5.0)):
            self._countdowns.pop(heater, None)
            return False
        self._countdowns[heater] = Countdown(target)
        return True

    def _calculate_and_broadcast_eta(self, data):
        """Calculate ETA for each heater and send to frontend.

        Filters heaters based on active printer profile configuration.

        Args:
            data (dict): Current temperature data with all available heaters
        """
        algorithm = self._settings.get(["algorithm"])

        heating_enabled = self._heating_enabled()

        cooldown_enabled = self._cooldown_enabled()
        cooldown_mode = self._cooldown_mode()
        cooldown_hyst_c = self._cooldown_hysteresis_c()

        payloads = []
        phases = []
        with self._lock:
            for heater, heater_data in data.items():
                if not isinstance(heater_data, Mapping):
                    continue
                if not self._is_heater_supported(heater):
                    continue
                if heater not in self._temp_history:
                    self._temp_history[heater] = deque(maxlen=self._history_maxlen)

                # OctoPrint may include non-numeric or None values (e.g. during
                # reconnect). Never allow exceptions to bubble out of the temperature
                # callback.
                target_raw = heater_data.get("target", 0)
                actual_raw = heater_data.get("actual", 0)

                try:
                    target = float(target_raw or 0)
                except _EXPECTED_ERRORS:
                    target = 0.0

                try:
                    actual = float(actual_raw or 0)
                except _EXPECTED_ERRORS:
                    actual = 0.0

                # Which way the heater is going, also while there is no ETA for it.
                phase = None
                if target > 0:
                    self._cooldown_countdowns.pop(heater, None)

                if target <= 0:
                    eta = None
                    eta_kind = None
                    cooldown_target = None

                    if cooldown_enabled:
                        cooldown_target = self._get_cooldown_display_target_c(
                            heater_name=heater,
                            actual_c=actual,
                            mode=cooldown_mode,
                            hysteresis_c=cooldown_hyst_c,
                        )

                        if cooldown_target is None:
                            self._debug_log_throttled(
                                time.time(),
                                15.0,
                                "Cooldown ETA not available (no target) heater=%s "
                                "mode=%s actual=%.1f",
                                str(heater),
                                str(cooldown_mode),
                                float(actual),
                            )

                        should_compute = False
                        if cooldown_target is not None:
                            if cooldown_mode == "ambient":
                                # cooldown_target already includes the band above ambient.
                                should_compute = actual > cooldown_target
                            else:
                                should_compute = actual > (
                                    cooldown_target + cooldown_hyst_c
                                )

                        if should_compute and cooldown_target is not None:
                            phase = "cooling"
                            cooldown_eta = self._calculate_cooldown_eta_seconds(
                                heater_name=heater,
                                actual_c=actual,
                                display_target_c=cooldown_target,
                                mode=cooldown_mode,
                                hysteresis_c=cooldown_hyst_c,
                            )
                            if cooldown_mode != "ambient":
                                cooldown_eta = self._count_down_cooling(
                                    heater, cooldown_target, cooldown_eta
                                )
                            if cooldown_eta is not None and cooldown_eta < 1:
                                cooldown_eta = None

                            if cooldown_eta is not None:
                                eta = cooldown_eta
                                eta_kind = "cooling"
                                if self._debug_logging_enabled:
                                    ch = self._cooldown_history.get(heater)
                                    self._debug_log(
                                        "Cooldown ETA calc heater=%s mode=%s actual=%.2f "
                                        "goal=%.2f samples=%d eta=%.1fs",
                                        str(heater),
                                        str(cooldown_mode),
                                        float(actual),
                                        float(cooldown_target),
                                        len(ch) if ch else 0,
                                        float(cooldown_eta),
                                    )
                            else:
                                hist_len = 0
                                try:
                                    h = self._cooldown_history.get(heater)
                                    hist_len = len(h) if h is not None else 0
                                except _EXPECTED_ERRORS:
                                    hist_len = 0
                                self._debug_log_throttled(
                                    time.time(),
                                    15.0,
                                    "Cooldown ETA not available (insufficient fit) "
                                    "heater=%s mode=%s "
                                    "actual=%.1f goal=%.1f hist=%d",
                                    str(heater),
                                    str(cooldown_mode),
                                    float(actual),
                                    float(cooldown_target),
                                    int(hist_len),
                                )
                elif actual >= target:
                    eta = None
                    eta_kind = None
                    cooldown_target = None
                elif heating_enabled and self._is_counting_down(heater, actual, target):
                    phase = "heating"
                    if algorithm == "exponential":
                        estimate = self._calculate_exponential_eta(heater, target)
                    else:
                        estimate = self._calculate_linear_eta(heater, target)
                    eta = self._countdowns[heater].update(time.time(), estimate)

                    # Log the computed value: without it the only way to audit a
                    # prediction after the fact is to replay the saved samples.
                    if self._debug_logging_enabled:
                        hist = self._temp_history.get(heater)
                        self._debug_log(
                            "ETA calc heater=%s algorithm=%s target=%.2f actual=%.2f "
                            "samples=%d estimate=%s eta=%s",
                            str(heater),
                            str(algorithm),
                            float(target),
                            float(actual),
                            len(hist) if hist else 0,
                            "None" if estimate is None else f"{float(estimate):.1f}s",
                            "None" if eta is None else f"{float(eta):.1f}s",
                        )

                    eta_kind = "heating" if eta is not None else None
                    cooldown_target = None
                else:
                    eta = None
                    eta_kind = None
                    cooldown_target = None

                # Prepare message payload; send outside the lock to keep the critical
                # section small.
                payloads.append(
                    {
                        "type": "eta_update",
                        "heater": heater,
                        "eta": eta,
                        "eta_kind": eta_kind,
                        "target": target,
                        "actual": actual,
                        "cooldown_target": cooldown_target,
                        "cooldown_mode": cooldown_mode if cooldown_enabled else None,
                    }
                )
                phases.append(phase)

        # Snapshot the MQTT publisher reference once so the null-check and
        # use cannot race a concurrent reassignment.
        mqtt_publisher = self._mqtt_publisher

        # Always send updates so the frontend can clear stale values.
        for payload, phase in zip(payloads, phases):
            self._plugin_manager.send_plugin_message(self._identifier, payload)

            # Publish to MQTT if enabled
            if mqtt_publisher is not None:
                try:
                    mqtt_publisher.publish_eta_update(
                        heater=payload.get("heater"),
                        eta=payload.get("eta"),
                        eta_kind=payload.get("eta_kind"),
                        target=payload.get("target"),
                        actual=payload.get("actual"),
                        cooldown_target=payload.get("cooldown_target"),
                        phase=phase,
                    )
                except (ConnectionError, OSError) as e:
                    self._logger.error("MQTT publish failed (connection): %s", str(e))
                except (AttributeError, RuntimeError, TypeError, ValueError) as e:
                    self._logger.debug("MQTT publish failed: %s", str(e))

    def _heating_enabled(self) -> bool:
        """Return whether heating ETA is enabled."""
        if not getattr(self, "_settings", None):
            return True
        try:
            return bool(self._settings.get_boolean(["enable_heating_eta"]))
        except _EXPECTED_ERRORS:
            return True

    def _cooldown_enabled(self) -> bool:
        """Return whether cooldown ETA is enabled."""
        if not getattr(self, "_settings", None):
            return False
        try:
            return bool(self._settings.get_boolean(["enable_cooldown_eta"]))
        except _EXPECTED_ERRORS:
            return False

    def _cooldown_mode(self) -> str:
        """Return cooldown mode: 'threshold' or 'ambient'."""
        if not getattr(self, "_settings", None):
            return "threshold"
        try:
            mode = self._settings.get(["cooldown_mode"])
            if mode in ("threshold", "ambient"):
                return str(mode)
        except _EXPECTED_ERRORS:
            pass
        return "threshold"

    def _cooldown_hysteresis_c(self) -> float:
        """Return cooldown hysteresis temperature in degrees Celsius."""
        if not getattr(self, "_settings", None):
            return 1.0
        try:
            v = float(self._settings.get_float(["cooldown_hysteresis_c"]))
            if v <= 0:
                return 1.0
            return v
        except _EXPECTED_ERRORS:
            return 1.0

    def _cooldown_fit_window_seconds(self) -> float:
        """Return cooldown fit window duration in seconds."""
        if not getattr(self, "_settings", None):
            return 120.0
        try:
            v = float(self._settings.get_int(["cooldown_fit_window_seconds"]))
            if v < 10:
                return 10.0
            if v > 1800:
                return 1800.0
            return v
        except _EXPECTED_ERRORS:
            return 120.0

    def _get_cooldown_threshold_target_c(self, heater_name: str) -> float | None:
        """Return fixed cooldown target (threshold mode) for a heater."""
        key = None
        if heater_name == "bed":
            key = "cooldown_target_bed"
        elif heater_name == "chamber":
            key = "cooldown_target_chamber"
        elif isinstance(heater_name, str) and heater_name.startswith("tool"):
            key = "cooldown_target_tool0"

        if not key:
            return None

        try:
            raw = self._settings.get([key])
            if raw is None or raw == "":
                return None
            value = float(raw)
            if not math.isfinite(value) or value <= 0:
                return None
            return value
        except _EXPECTED_ERRORS:
            return None

    def _get_cooldown_ambient_c(self, heater_name: str) -> float | None:
        """Return ambient temperature for ambient-mode.

        If a user-provided ambient temp is not set, fall back to a conservative
        estimate from the minimum temperature in the recent cooldown history.
        """
        try:
            raw = self._settings.get(["cooldown_ambient_temp"])
            if raw is not None and raw != "":
                v = float(raw)
                if math.isfinite(v) and v > -50:
                    return v
        except _EXPECTED_ERRORS:
            pass

        base = self._cooldown_ambient_baseline.get(heater_name)
        if base is not None and math.isfinite(base):
            return float(base)

        hist = self._cooldown_history.get(heater_name)
        if not hist:
            return None

        now = time.time()
        window = max(self._cooldown_fit_window_seconds(), 60.0)
        recent = [temp for ts, temp in hist if ts > now - window and math.isfinite(temp)]
        if len(recent) < 3:
            return None

        mn = min(recent)
        # If the minimum is essentially "now" (still very hot), it's not a useful
        # ambient estimate. In that case, require the user-provided ambient or an
        # already learned baseline.
        try:
            current = float(recent[-1])
        except _EXPECTED_ERRORS:
            current = mn
        if mn >= (current - 2.0):
            return None

        amb = mn - 0.5
        if not math.isfinite(amb):
            return None
        return amb

    def _get_cooldown_display_target_c(
        self,
        heater_name: str,
        actual_c: float,
        mode: str,
        hysteresis_c: float,
    ) -> float | None:
        """Return the cooldown goal temperature displayed in the UI."""
        _ = actual_c
        if mode == "ambient":
            amb = self._get_cooldown_ambient_c(heater_name)
            if amb is None:
                return None
            band = max(1.0, hysteresis_c)
            return amb + band

        return self._get_cooldown_threshold_target_c(heater_name)

    def _calculate_cooldown_eta_seconds(
        self,
        heater_name: str,
        actual_c: float,
        display_target_c: float,
        mode: str,
        hysteresis_c: float,
    ) -> float | None:
        """Calculate cooldown ETA in seconds."""
        if not math.isfinite(actual_c) or not math.isfinite(display_target_c):
            return None
        if actual_c <= display_target_c:
            return None

        if mode == "ambient":
            amb = self._get_cooldown_ambient_c(heater_name)
            if amb is None:
                return None
            band = max(1.0, hysteresis_c)
            goal = amb + band
            return self._calculate_cooldown_exponential_eta(
                heater_name=heater_name, ambient_c=amb, goal_c=goal
            )

        hist = self._cooldown_history.get(heater_name)
        if not hist:
            return None
        return calculator.calculate_cooldown_convection_eta(
            hist,
            self._cooldown_room_c(heater_name),
            display_target_c,
            self._cooldown_fit_window_seconds(),
        )

    def _cooldown_room_c(self, heater_name: str) -> float:
        """Return the room temperature a heater cools down to in threshold mode.

        The lowest reading with the heater off is above it as long as the heater was hot
        all along, so an ordinary room is assumed until the plugin has seen a lower one.
        """
        learned = self._cooldown_ambient_baseline.get(heater_name)
        if learned is None:
            return ASSUMED_ROOM_C
        return max(COLDEST_ROOM_C, min(learned, ASSUMED_ROOM_C))

    def _count_down_cooling(
        self, heater: str, goal_c: float, estimate: float | None
    ) -> float | None:
        """Even out the ETAs of a cool-down, as for a heat-up.

        Call it with ``self._lock`` held.

        Args:
            heater (str): Heater name (bed, tool0, chamber)
            goal_c (float): Temperature the countdown runs to
            estimate (float | None): Newly calculated seconds, None if there are none

        Returns:
            float | None: Seconds to show, or None while there is nothing to go by
        """
        running = self._cooldown_countdowns.get(heater)
        if running is None or running.target != goal_c:
            running = self._cooldown_countdowns[heater] = Countdown(goal_c)
        return running.update(time.time(), estimate)

    def _calculate_cooldown_exponential_eta(
        self, heater_name: str, ambient_c: float, goal_c: float
    ) -> float | None:
        """Exponential cooldown ETA (Newton's law of cooling)."""
        hist = self._cooldown_history.get(heater_name)
        if not hist:
            return None

        window = self._cooldown_fit_window_seconds()
        return calculator.calculate_cooldown_exponential_eta(
            hist, ambient_c, goal_c, window
        )

    def _calculate_linear_eta(self, heater, target):
        """Calculate ETA assuming constant heating rate.

        Args:
            heater (str): Heater name (bed, tool0, chamber)
            target (float): Target temperature

        Returns:
            float: Estimated seconds to target, or None if insufficient data
        """
        history = self._temp_history.get(heater)
        if not history:
            return None

        return calculator.calculate_linear_eta(history, target)

    def _calculate_exponential_eta(self, heater, target):
        """Calculate ETA accounting for thermal asymptotic behavior.

        Uses model: T(t) = T_final - (T_final - T_0) * e^(-t/tau)

        Args:
            heater (str): Heater name
            target (float): Target temperature

        Returns:
            float: Estimated seconds to target, or None if insufficient data
        """
        history = self._temp_history.get(heater)
        if not history:
            return None

        return calculator.calculate_exponential_eta(history, target)

    # SettingsPlugin mixin
    def get_settings_defaults(self):
        """Return the default settings for the plugin.

        Returns:
            dict: Dictionary containing default plugin settings.
        """
        return {
            "enabled": True,
            "enable_heating_eta": True,
            "suppress_while_printing": False,
            "show_in_sidebar": True,
            "show_in_navbar": True,
            "show_in_tab": True,
            "show_progress_bars": True,
            "show_historical_graph": True,
            "historical_graph_window_seconds": 180,
            "temp_display": "octoprint",
            "threshold_unit": "octoprint",
            "debug_logging": False,
            "threshold_start": 5.0,
            "algorithm": "exponential",
            "update_interval": 1.0,
            "history_size": 60,
            # Persistence (advanced; protects SD cards on long-running phases)
            "persist_backoff_reset_s": 30.0,
            "persist_backoff_initial_s": 60.0,
            "persist_backoff_max_s": 300.0,
            "persist_max_json_bytes": 256 * 1024,
            # Cool Down ETA
            "enable_cooldown_eta": True,
            "cooldown_mode": "threshold",
            "cooldown_target_tool0": 50.0,
            "cooldown_target_bed": 40.0,
            "cooldown_target_chamber": 30.0,
            "cooldown_ambient_temp": None,
            "cooldown_hysteresis_c": 1.0,
            "cooldown_fit_window_seconds": 120,
            # Extended settings: status colors
            "color_mode": "bands",
            "color_heating": "#5cb85c",
            "color_cooling": "#337ab7",
            "color_idle": "#777777",
            # Extended settings: sound alerts
            "sound_enabled": False,
            "sound_target_reached": False,
            "sound_cooldown_finished": False,
            "sound_volume": 0.5,
            "sound_min_interval_s": 10.0,
            # Extended settings: browser notifications (toast)
            "notification_enabled": False,
            "notification_target_reached": False,
            "notification_cooldown_finished": False,
            "notification_timeout_s": 6.0,
            "notification_min_interval_s": 10.0,
            # MQTT settings (publishing via the OctoPrint-MQTT plugin;
            # broker connection settings live in that plugin)
            "mqtt_enabled": False,
            "mqtt_base_topic": "octoprint/temp_eta",
            "mqtt_append_instance": True,
            # None until the first start stores it, see _mqtt_instance().
            "mqtt_instance_name": None,
            "mqtt_qos": 0,
            "mqtt_retain": False,
            "mqtt_publish_interval": 1.0,
            "mqtt_discovery_enabled": False,
            "mqtt_discovery_prefix": "homeassistant",
        }

    def get_settings_version(self) -> int:
        """Return the settings format version for migration handling."""
        return 3

    def on_settings_migrate(self, target: int, current: int | None) -> None:
        """Migrate stored plugin settings to the current format.

        Version 2 delegates the MQTT broker connection to the OctoPrint-MQTT
        plugin; the plugin's own broker settings (including the stored
        password) are removed from config.yaml.
        """
        if current is None or current < 2:
            remove = getattr(self._settings, "remove", None)
            for key in (
                "mqtt_broker_host",
                "mqtt_broker_port",
                "mqtt_username",
                "mqtt_password",
                "mqtt_use_tls",
                "mqtt_tls_insecure",
            ):
                if callable(remove):
                    try:
                        remove([key])
                        continue
                    except _EXPECTED_ERRORS:
                        pass
                self._settings.set([key], None)
            self._logger.info(
                "Migrated MQTT settings: broker configuration is now handled "
                "by the OctoPrint-MQTT plugin"
            )
        if current is None or current < 3:
            self._migrate_mqtt_instance(current)

    def _migrate_mqtt_instance(self, current: int | None) -> None:
        """Version 3: an instance name plus a switch replace the appearance flag."""
        if self._settings.get(["mqtt_instance_name"]) is None:
            name, append = self._legacy_mqtt_instance(current)
            self._settings.set(["mqtt_instance_name"], name)
            self._settings.set(["mqtt_append_instance"], append)
        remove = getattr(self._settings, "remove", None)
        for key in ("mqtt_use_appearance_name", "mqtt_custom_identifier"):
            if callable(remove):
                try:
                    remove([key])
                    continue
                except _EXPECTED_ERRORS:
                    pass
            self._settings.set([key], None)

    def _get_appearance_name(self) -> str | None:
        """Get the printer's appearance name from OctoPrint settings.

        Returns:
            Optional[str]: The appearance name if available, None otherwise.
        """
        try:
            # Access OctoPrint's settings through the plugin's settings manager
            appearance_name = self._settings.global_get(["appearance", "name"])
            if appearance_name and isinstance(appearance_name, str):
                return appearance_name.strip()
        except Exception as e:  # noqa: BLE001  # pylint: disable=broad-exception-caught
            # Defensive: reading appearance is best-effort, never break startup.
            self._logger.debug("Failed to read appearance name: %s", str(e))
        return None

    # TemplatePlugin mixin
    def get_template_vars(self) -> dict[str, Any]:
        """Expose the plugin version to the settings header.

        Returns:
            Template variables; OctoPrint prefixes them with ``plugin_<id>_``.
        """
        return {"version": self._plugin_version}

    def is_template_autoescaped(self) -> bool:  # pyright: ignore
        """Enable autoescaping for all plugin templates.

        Opt-in to OctoPrint's template autoescaping (OctoPrint 1.11+) to reduce
        XSS risk from unescaped injected variables.

        Returns:
            bool: True to enable autoescaping.
        """
        return True

    def get_template_configs(self):
        """Configure which templates to use and how to bind them.

        Returns:
            list: List of template configuration dictionaries.
        """
        return [
            {"type": "navbar", "custom_bindings": True},
            {
                "type": "sidebar",
                "custom_bindings": True,
                "name": gettext("Temperature ETA"),
                "icon": "fa fa-clock",
            },
            # Use OctoPrint's default settingsViewModel binding for settings UI.
            {"type": "settings", "custom_bindings": True},
            {"type": "tab", "custom_bindings": False},
        ]

    def on_settings_save(self, data: dict[str, Any]) -> dict[str, Any]:
        """Persist settings and clear UI/state when disabling the plugin.

        OctoPrint applies settings changes only on save. When the plugin is disabled,
        we actively clear any previously shown countdowns in navbar/tab so the UI
        does not keep showing stale values.

        Args:
            data (dict): Settings data posted from the UI.
        """
        if not getattr(self, "_settings", None):
            return {}

        self._sanitize_settings_payload(data)

        was_enabled = bool(self._settings.get_boolean(["enabled"]))
        old_debug = bool(getattr(self, "_debug_logging_enabled", False))
        old_history_maxlen = self._read_history_maxlen_setting()
        saved = octoprint.plugin.SettingsPlugin.on_settings_save(self, data)
        is_enabled = bool(self._settings.get_boolean(["enabled"]))

        self._refresh_debug_logging_flag()
        self._refresh_runtime_caches()
        if old_debug != bool(self._debug_logging_enabled):
            self._logger.info(
                "Debug logging %s",
                "enabled" if self._debug_logging_enabled else "disabled",
            )

        new_history_maxlen = self._read_history_maxlen_setting()
        if new_history_maxlen != old_history_maxlen:
            self._set_history_maxlen(new_history_maxlen)

        if was_enabled and not is_enabled:
            self._clear_all_heaters_frontend()

        # Reconfigure the MQTT publisher; its next tick moves or clears topics
        self._configure_mqtt_publisher()

        return saved if isinstance(saved, dict) else {}

    def _sanitize_settings_payload(self, data: dict[str, Any]) -> None:
        """Sanitize posted settings values in-place.

        This is a safety net in addition to UI validation.
        """

        def _clamp_float(
            key: str,
            min_value: float,
            max_value: float,
            default: float | None = None,
        ) -> None:
            """Clamp data[key] to [min_value, max_value].

            Empty/unparsable values become *default* (min_value if not given).
            """
            if key not in data:
                return
            fallback = float(min_value if default is None else default)
            raw = data.get(key)
            if raw is None or raw == "":
                data[key] = fallback
                return
            try:
                value = float(raw)
            except _EXPECTED_ERRORS:
                data[key] = fallback
                return

            data[key] = float(max(min_value, min(value, max_value)))

        def _clamp_int(
            key: str,
            min_value: int,
            max_value: int,
            default: int | None = None,
        ) -> None:
            """Clamp data[key] to [min_value, max_value].

            Empty/unparsable values become *default* (min_value if not given).
            """
            if key not in data:
                return
            fallback = int(min_value if default is None else default)
            raw = data.get(key)
            if raw is None or raw == "":
                data[key] = fallback
                return
            try:
                value = int(float(raw))
            except _EXPECTED_ERRORS:
                data[key] = fallback
                return
            data[key] = int(max(min_value, min(value, max_value)))

        # General / heating ETA
        _clamp_float("threshold_start", 1.0, 50.0)
        _clamp_float("update_interval", 0.1, 5.0)
        _clamp_int("history_size", 10, 300)
        _clamp_int("historical_graph_window_seconds", 30, 1800)

        # Sound alerts / notifications
        _clamp_float("sound_volume", 0.0, 1.0)
        _clamp_float("sound_min_interval_s", 0.0, 300.0)
        _clamp_float("notification_timeout_s", 1.0, 60.0)
        _clamp_float("notification_min_interval_s", 0.0, 300.0)

        # Cool-down ETA
        _clamp_float("cooldown_target_tool0", 0.0, 400.0)
        _clamp_float("cooldown_target_bed", 0.0, 200.0)
        _clamp_float("cooldown_target_chamber", 0.0, 100.0)
        _clamp_float("cooldown_hysteresis_c", 0.1, 20.0)
        _clamp_int("cooldown_fit_window_seconds", 10, 1800)

        # MQTT (mirror the min/max constraints of the settings UI)
        _clamp_int("mqtt_qos", 0, 2)
        _clamp_float("mqtt_publish_interval", 0.1, 60.0, default=1.0)

        # Optional ambient: keep None if invalid/out of range.
        if "cooldown_ambient_temp" in data:
            raw = data.get("cooldown_ambient_temp")
            if raw is None or raw == "":
                data["cooldown_ambient_temp"] = None
            else:
                try:
                    v = float(raw)
                except _EXPECTED_ERRORS:
                    v = None
                if v is None or v < 0.0 or v > 80.0:
                    data["cooldown_ambient_temp"] = None
                else:
                    data["cooldown_ambient_temp"] = float(v)

    def _clear_all_heaters_frontend(self):
        """Clear ETA display in the frontend for all known heaters."""
        if not getattr(self, "_plugin_manager", None):
            return

        with self._lock:
            heaters = list(self._temp_history.keys())
            for heater in heaters:
                self._temp_history[heater].clear()
            self._countdowns.clear()

        self._send_clear_messages(heaters)

    def _send_clear_messages(self, heaters) -> None:
        """Send eta_update clear messages for a list of heaters."""
        if not getattr(self, "_plugin_manager", None):
            return

        for heater in heaters or []:
            self._plugin_manager.send_plugin_message(
                self._identifier,
                {
                    "type": "eta_update",
                    "heater": heater,
                    "eta": None,
                    "target": None,
                    "actual": None,
                },
            )

    def _send_history_reset_message(
        self,
        reason: str,
        old_profile_id: str | None = None,
        profile_id: str | None = None,
    ) -> None:
        """Tell the frontend to clear any client-side history/graph state.

        The historical graph keeps a client-side buffer separate from the backend's
        persisted history. When profiles change (or histories are reset), we must
        explicitly clear that buffer to avoid showing points from a previous profile.
        """
        if not getattr(self, "_plugin_manager", None):
            return

        payload: dict[str, Any] = {"type": "history_reset", "reason": str(reason)}
        if old_profile_id is not None:
            payload["old_profile_id"] = str(old_profile_id)
        if profile_id is not None:
            payload["profile_id"] = str(profile_id)

        self._plugin_manager.send_plugin_message(self._identifier, payload)

    # AssetPlugin mixin
    def get_assets(self):
        """Return static assets (JS, CSS, LESS) to be included.

        Returns:
            dict: Dictionary with asset types and their file paths.
        """
        return {
            # temp_eta-mqtt.js is the MQTT settings tab shared with other plugins.
            "js": [
                "js/temp_eta-mqtt.js",
                "js/temp_eta.js",
                "js/settings_help.js",
            ],
            # Ship pre-compiled CSS rather than LESS: OctoPrint only compiles
            # LESS when a server-side compiler (lesscpy / Node lessc) is present,
            # which is not guaranteed on a pip-installed plugin. Without it the
            # LESS is silently dropped from the bundle, so none of the plugin's
            # styling (graph colours included) reaches the page. The .less stays
            # in the source tree as the editable origin; regenerate temp_eta.css
            # with `npx less less/temp_eta.less css/temp_eta.css` after editing.
            "css": ["css/temp_eta.css", "css/settings_help.css"],
        }

    # SimpleApiPlugin mixin
    def is_api_protected(self) -> bool:  # type: ignore[override]
        """Whether the Simple API requires an authenticated user.

        OctoPrint's default for this will switch from False to True in the
        future. We explicitly opt in to avoid relying on defaults.
        """
        return True

    def is_api_adminonly(self) -> bool:  # type: ignore[override]
        """Whether the Simple API is restricted to admin users."""
        return True

    def get_api_commands(self) -> dict[str, list]:  # type: ignore[override]
        """Return supported Simple API commands for the plugin."""
        return {
            "reset_profile_history": [],
            "reset_settings_defaults": [],
        }

    def on_api_get(self, _request: Any):  # type: ignore[override]
        """Return plugin status for the Simple API GET endpoint.

        Exposes whether the OctoPrint-MQTT plugin (the delegation target for
        all MQTT publishing) is available and whether MQTT publishing is
        enabled, so the settings UI can warn when the MQTT plugin is missing.
        The broker connection itself is owned by the OctoPrint-MQTT plugin.
        """
        publisher = self._mqtt_publisher
        return jsonify(
            {
                "mqtt_available": bool(
                    publisher is not None and publisher.is_mqtt_plugin_available()
                ),
                "mqtt_enabled": bool(self._settings.get_boolean(["mqtt_enabled"])),
                "mqtt_status": publisher.status_info() if publisher else None,
                "mqtt_instance_placeholder": self._mqtt_instance()[0]
                or self._get_appearance_name()
                or "",
            }
        )

    def on_api_command(self, command: str, _data: dict[str, Any]):  # type: ignore[override]  # noqa: E501
        """Handle Simple API commands."""
        if command == "reset_profile_history":
            deleted_count = self._reset_all_profile_histories()
            profile_id = self._get_current_profile_id()
            logger = getattr(self, "_logger", None)
            if logger is not None:
                logger.info(
                    "Reset persisted history for all profiles (trigger_profile=%s "
                    "deleted_files=%d)",
                    str(profile_id),
                    int(deleted_count),
                )
            return jsonify(
                {
                    "success": True,
                    "profile_id": profile_id,
                    "deleted_files": deleted_count,
                }
            )

        if command == "reset_settings_defaults":
            self._reset_user_settings_to_defaults()
            logger = getattr(self, "_logger", None)
            if logger is not None:
                logger.info("Restored plugin settings defaults (user-editable keys)")

            # Notify all connected clients so the settings UI can refresh via
            # requestData().
            if getattr(self, "_plugin_manager", None):
                try:
                    self._plugin_manager.send_plugin_message(
                        self._identifier, {"type": "settings_reset"}
                    )
                except _EXPECTED_ERRORS:
                    pass

            return jsonify({"success": True, "message": gettext("Defaults restored.")})

        return jsonify({"success": False, "error": "unknown_command"})

    # Softwareupdate hook
    def get_update_information(self):
        """Provide update information for the Software Update plugin.

        Returns:
            dict: Update configuration for the plugin.
        """
        return {
            "temp_eta": {
                "displayName": "Temperature ETA Plugin",
                "displayVersion": self._plugin_version,
                # version check: github repository
                "type": "github_release",
                "user": "Ajimaru",
                "repo": "OctoPrint-TempETA",
                "current": self._plugin_version,
                # Pre-releases are offered only on the pre-release channel; its key must
                # differ from the stable branch, or OctoPrint treats the channel as
                # stable.
                "stable_branch": {
                    "name": "Stable",
                    "branch": "main",
                    "commitish": ["main"],
                },
                "prerelease_branches": [
                    {
                        "name": "Pre-release",
                        "branch": "prerelease",
                        "commitish": ["main", "dev"],
                    }
                ],
                # update method: pip
                "pip": "https://github.com/Ajimaru/OctoPrint-TempETA/archive/{target_version}.zip",  # noqa: E501
            }
        }


__plugin_name__ = "Temperature ETA"
__plugin_author__ = "Ajimaru"
__plugin_url__ = "https://github.com/Ajimaru/OctoPrint-TempETA"
__plugin_description__ = (
    "OctoPrint plugin to show estimated time remaining for printer heating"
)
__plugin_license__ = "AGPL-3.0-or-later"
__plugin_version__ = VERSION
__plugin_pythoncompat__ = ">=3.9,<3.16"
__plugin_implementation__ = TempETAPlugin()

__plugin_hooks__ = {
    "octoprint.plugin.softwareupdate.check_config": (
        __plugin_implementation__.get_update_information
    ),
}
