/**
 * View model for the OctoPrint Temperature ETA plugin: navbar, sidebar, tab, graphs,
 * sound and toast alerts, settings validation.
 *
 * Implements OctoPrint issue #469 (temperature countdown/ETA display).
 * Author: Ajimaru
 * License: AGPLv3
 */
/** biome-ignore-all lint/correctness/noInnerDeclarations: Keep legacy function-scoped var behavior stable in this runtime file. */
/**
 * Type documentation lives in `temp_eta.docs.js` (non-runtime) to keep this file runtime-focused.
 */
$(() => {
    /**
     * Read an attribute from a jQuery element, with a fallback for missing or empty values.
     *
     * @param {jQuery} $el - Element to read from.
     * @param {string} name - Attribute name.
     * @param {*} fallback - Returned when the attribute is missing or empty.
     * @returns {*} Attribute value or fallback.
     */
    function _attrOr($el, name, fallback) {
        var v = $el?.length ? $el.attr(name) : null;
        if (v === undefined || v === null || v === "") {
            return fallback;
        }
        return v;
    }

    /**
     * Show a PNotify message, or an alert when PNotify is not available.
     *
     * @param {string} type - PNotify type, e.g. `success` or `error`.
     * @param {string} title - Title.
     * @param {string} text - Message.
     */
    function _notify(type, title, text) {
        if (window.PNotify) {
            new PNotify({title: title, text: text, type: type});
        } else {
            window.alert(`${title}\n${text}`);
        }
    }

    /**
     * Show a small auto-hiding toast in the top right corner.
     *
     * @param {string} type - PNotify type.
     * @param {string} title - Title.
     * @param {string} text - Message.
     * @param {number} [delayMs] - Display time, default 6000 ms.
     * @param {string} [extraClass] - Extra CSS class for the toast.
     */
    function _toast(type, title, text, delayMs, extraClass) {
        if (window.PNotify) {
            var delay =
                typeof delayMs === "number" && Number.isFinite(delayMs) ? delayMs : 6000;
            delay = Math.max(1000, Math.min(60000, delay));
            var extra = typeof extraClass === "string" ? extraClass : "";
            if (extra && extra.charAt(0) !== " ") {
                extra = ` ${extra}`;
            }
            new PNotify({
                title: title,
                text: text,
                type: type,
                icon: false,
                hide: true,
                delay: delay,
                addclass: `temp-eta-toast${extra}`,
                buttons: {closer: true, sticker: false},
                history: {history: false}
            });
        } else {
            _notify(type, title, text);
        }
    }

    /**
     * Ask for confirmation with OctoPrint's dialog helper, or `confirm()` as fallback.
     *
     * @param {string} title - Dialog title.
     * @param {string} text - Question.
     * @param {Function} onYes - Called when confirmed.
     * @param {Function} [onNo] - Called when cancelled.
     */
    function _confirmAction(title, text, onYes, onNo) {
        try {
            if (typeof window.showConfirmationDialog === "function") {
                // OctoPrint UI helper (if available)
                window.showConfirmationDialog({
                    title: title,
                    message: text,
                    onproceed: () => {
                        onYes();
                    },
                    oncancel: () => {
                        if (typeof onNo === "function") {
                            onNo();
                        }
                    }
                });
                return;
            }
        } catch (_e) {
            // Fall back to window.confirm
        }

        var ok = window.confirm(`${title}\n\n${text}`);
        if (ok) {
            onYes();
        } else if (typeof onNo === "function") {
            onNo();
        }
    }

    // Settings button handler. We keep this as a delegated event handler so it
    // works regardless of how the settings template is bound.
    $(document).on("click", "#temp_eta_reset_profile_history", function (e) {
        e.preventDefault();

        var $btn = $(this);

        var notifyTitle = _attrOr($btn, "data-notify-title", "TempETA");
        var confirmTitle = _attrOr($btn, "data-confirm-title", notifyTitle);
        var confirmText = _attrOr($btn, "data-confirm-text", "Are you sure?");
        var successTitle = _attrOr($btn, "data-success-title", notifyTitle);
        var successGeneric = _attrOr($btn, "data-success-text-generic", "Done.");
        var successWithCount = _attrOr(
            $btn,
            "data-success-text-with-count",
            "Deleted ({count})."
        );
        var successNone = _attrOr($btn, "data-success-text-none", "Nothing to delete.");
        var errorTitle = _attrOr($btn, "data-error-title", notifyTitle);
        var errorText = _attrOr($btn, "data-error-text", "Failed.");
        var errorNoApi = _attrOr(
            $btn,
            "data-error-no-api",
            "OctoPrint API not available."
        );

        _confirmAction(confirmTitle, confirmText, () => {
            $btn.prop("disabled", true);

            if (!window.OctoPrint || !OctoPrint.simpleApiCommand) {
                _notify("error", errorTitle, errorNoApi);
                $btn.prop("disabled", false);
                return;
            }

            OctoPrint.simpleApiCommand("temp_eta", "reset_profile_history", {})
                .done((resp) => {
                    if (resp?.success) {
                        var deletedFiles =
                            typeof resp.deleted_files === "number"
                                ? resp.deleted_files
                                : null;
                        if (deletedFiles === null) {
                            _notify("success", successTitle, successGeneric);
                        } else if (deletedFiles > 0) {
                            _notify(
                                "success",
                                successTitle,
                                successWithCount.replace("{count}", String(deletedFiles))
                            );
                        } else {
                            _notify("success", successTitle, successNone);
                        }
                    } else {
                        _notify("error", errorTitle, errorText);
                    }
                })
                .fail(() => {
                    _notify("error", errorTitle, errorText);
                })
                .always(() => {
                    $btn.prop("disabled", false);
                });
        });
    });

    $(document).on("click", "#temp_eta_restore_defaults", function (e) {
        e.preventDefault();

        var $btn = $(this);
        var notifyTitle = _attrOr($btn, "data-notify-title", "TempETA");
        var confirmTitle = _attrOr($btn, "data-confirm-title", notifyTitle);
        var confirmText = _attrOr($btn, "data-confirm-text", "Are you sure?");
        var successTitle = _attrOr($btn, "data-success-title", notifyTitle);
        var successText = _attrOr($btn, "data-success-text", "Done.");
        var errorTitle = _attrOr($btn, "data-error-title", notifyTitle);
        var errorText = _attrOr($btn, "data-error-text", "Failed.");
        var errorNoApi = _attrOr(
            $btn,
            "data-error-no-api",
            "OctoPrint API not available."
        );

        _confirmAction(confirmTitle, confirmText, () => {
            $btn.prop("disabled", true);

            if (!window.OctoPrint || !OctoPrint.simpleApiCommand) {
                _notify("error", errorTitle, errorNoApi);
                $btn.prop("disabled", false);
                return;
            }

            OctoPrint.simpleApiCommand("temp_eta", "reset_settings_defaults", {})
                .done((resp) => {
                    if (resp?.success) {
                        // Message may be provided by backend, but we prefer i18n text from template.
                        _notify("success", successTitle, successText);
                    } else {
                        _notify("error", errorTitle, errorText);
                    }
                })
                .fail(() => {
                    _notify("error", errorTitle, errorText);
                })
                .always(() => {
                    $btn.prop("disabled", false);
                });
        });
    });

    /**
     * View model behind the navbar, sidebar, tab and settings of Temperature ETA.
     *
     * @param {Array} parameters - Injected settings, printer state, printer profiles and login state view models.
     */
    function TempETAViewModel(parameters) {
        var self = this;

        /**
         * Translate a string with OctoPrint's gettext when available.
         *
         * @param {string} msgid - Source string.
         * @returns {string} Translation or the source string.
         */
        function _gettext(msgid) {
            if (typeof window !== "undefined" && typeof window.gettext === "function") {
                return window.gettext(msgid);
            }

            if (typeof gettext === "function") {
                return gettext(msgid);
            }

            return msgid;
        }

        self.settingsViewModel = parameters[0];
        self.loginState = parameters[3] || null;
        self.isAdmin = ko.pureComputed(() => {
            try {
                if (self.loginState && typeof self.loginState.isAdmin === "function") {
                    return !!self.loginState.isAdmin();
                }
            } catch (_e) {
                // ignore
            }
            return false;
        });

        /**
         * Find the settings object that holds `plugins.temp_eta` and `appearance`; its nesting
         * differs between OctoPrint versions.
         *
         * @returns {?Object} Settings root.
         */
        self._resolveSettingsRoot = () => {
            // OctoPrint versions can differ in how the settings model is nested.
            // We want an object where `plugins.temp_eta.*` and `appearance.*` exist.
            var s = null;
            try {
                s = self.settingsViewModel?.settings;
                if (typeof s === "function") {
                    s = s();
                }
            } catch (_e) {
                s = null;
            }

            if (s?.plugins) {
                return s;
            }
            if (s?.settings?.plugins) {
                return s.settings;
            }

            return {};
        };

        // Expose the actual settings data object as `settings` so the settings template
        // can use `settings.plugins.temp_eta.*` even when custom bindings are enabled.
        self.settings = self._resolveSettingsRoot();
        self.printerState = parameters[1];
        self.printerProfiles = parameters[2];

        /**
         * Return the plugin's settings container, or null before the dialog is rendered.
         *
         * @returns {?jQuery} Settings root element.
         */
        self._getSettingsDialogRoot = () => {
            var $root = $("#settings_plugin_temp_eta");
            if (!$root.length) {
                $root = $(".temp-eta-settings");
            }
            return $root.length ? $root : null;
        };

        /**
         * Bind the lazily injected settings template once (custom bindings). It stays
         * bound when the dialog closes: binding again would repeat every rendered list
         * inside itself.
         */
        self._bindSettingsIfNeeded = () => {
            // With custom_bindings=True the settings template is injected lazily when the
            // settings dialog opens. Bind it then, and guard against double-binding.
            var resolvedSettings = self._resolveSettingsRoot();
            if (!resolvedSettings?.plugins?.temp_eta) {
                // First-load race: settings can be temporarily unavailable right after
                // startup or settings dialog open. Retry later instead of binding against
                // an incomplete model.
                return;
            }
            self.settings = resolvedSettings;
            var $root = self._getSettingsDialogRoot();
            if (!$root) {
                return;
            }

            var rootEl = $root.get(0);
            if ($(rootEl).data("tempEtaKoBound")) {
                return;
            }

            try {
                ko.applyBindings(self, rootEl);
                $(rootEl).data("tempEtaKoBound", true);

                // Install validation handlers for numeric inputs in the settings dialog.
                self._installSettingsValidationHandlers(rootEl);
            } catch (_e) {
                // Ignore binding errors; OctoPrint may re-render parts of the dialog.
                // Keeping this quiet avoids spamming the log for transient timing issues.
            }
        };

        /**
         * Read the localized validation messages from the settings template.
         *
         * @returns {Object} Message templates by kind.
         */
        self._getValidationMessages = () => {
            var $m = $("#temp_eta_validation_messages");
            return {
                title: _attrOr($m, "data-title", "Temperature ETA"),
                invalid: _attrOr($m, "data-msg-invalid", "Please enter a valid number."),
                min: _attrOr(
                    $m,
                    "data-msg-min",
                    "Please enter a value of at least {min}."
                ),
                max: _attrOr(
                    $m,
                    "data-msg-max",
                    "Please enter a value of at most {max}."
                ),
                range: _attrOr(
                    $m,
                    "data-msg-range",
                    "Please enter a value between {min} and {max}."
                ),
                fix: _attrOr(
                    $m,
                    "data-msg-fix",
                    "Please fix the highlighted settings values before saving."
                )
            };
        };

        /**
         * Fill `{name}` placeholders in a validation message.
         *
         * @param {string} template - Message with placeholders.
         * @param {Object} [params] - Values by placeholder name.
         * @returns {string} Message.
         */
        self._formatValidationMessage = (template, params) => {
            var msg = String(template || "");
            params = params || {};
            Object.keys(params).forEach((k) => {
                msg = msg.replace(`{${k}}`, String(params[k]));
            });
            return msg;
        };

        /**
         * Remove the error state and message from a settings input.
         *
         * @param {Element} inputEl - Input element.
         */
        self._clearValidationForInput = (inputEl) => {
            var $input = $(inputEl); // nosemgrep: jquery-insecure-selector
            $input.removeAttr("aria-invalid");
            var $cg = $input.closest(".control-group");
            $cg.removeClass("error");
            var $controls = $input.closest(".controls");
            $controls.find(".temp-eta-validation-error").remove();
        };

        /**
         * Mark a settings input as invalid and show the message next to it.
         *
         * @param {Element} inputEl - Input element.
         * @param {string} message - Error text.
         */
        self._setValidationForInput = (inputEl, message) => {
            var $input = $(inputEl); // nosemgrep: jquery-insecure-selector
            $input.attr("aria-invalid", "true");
            var $cg = $input.closest(".control-group");
            $cg.addClass("error");
            var $controls = $input.closest(".controls");
            $controls.find(".temp-eta-validation-error").remove();
            $('<p class="help-block temp-eta-validation-error"></p>')
                .text(String(message || ""))
                .appendTo($controls);
        };

        /**
         * @param {*} v - Value to check.
         * @returns {boolean} True for undefined, null and blank strings.
         */
        self._isEmptyValue = (v) =>
            v === undefined || v === null || String(v).trim() === "";

        /**
         * Parse a finite number.
         *
         * @param {*} v - Raw value.
         * @returns {?number} The number, or null.
         */
        self._parseFiniteNumber = (v) => {
            var n = parseFloat(v);
            if (!Number.isFinite(n)) {
                return null;
            }
            return n;
        };

        /**
         * Validate one numeric settings input against its min and max attributes.
         *
         * @param {Element} inputEl - Input element.
         * @returns {boolean} True when valid.
         */
        self._validateNumberInput = (inputEl) => {
            var $input = $(inputEl); // nosemgrep: jquery-insecure-selector
            self._clearValidationForInput(inputEl);

            if (!$input.is(":enabled")) {
                return true;
            }

            var allowEmpty =
                String($input.attr("data-allow-empty") || "").toLowerCase() === "true";
            var raw = $input.val();
            // Browsers report text in a number field as an empty value.
            var isText = inputEl.validity?.badInput;
            if (allowEmpty && self._isEmptyValue(raw) && !isText) {
                return true;
            }

            var msgs = self._getValidationMessages();
            var n = self._parseFiniteNumber(raw);
            if (n === null) {
                self._setValidationForInput(inputEl, msgs.invalid);
                return false;
            }

            // Default rule: numeric settings should never be negative.
            var minAttr = $input.attr("min");
            var maxAttr = $input.attr("max");
            var minVal = self._parseFiniteNumber(minAttr);
            var maxVal = self._parseFiniteNumber(maxAttr);

            // Special-case: threshold input is displayed in the selected unit and
            // represents a delta, not an absolute temperature.
            if ($input.attr("id") === "temp_eta_threshold") {
                try {
                    if (self._effectiveThresholdUnit() === "f") {
                        minVal = (1.0 * 9.0) / 5.0;
                        maxVal = (50.0 * 9.0) / 5.0;
                    } else {
                        minVal = 1.0;
                        maxVal = 50.0;
                    }
                } catch (_e) {
                    // ignore
                }
            }

            if (minVal === null) {
                minVal = 0.0;
            }
            minVal = Math.max(0.0, minVal);

            if (n < minVal) {
                self._setValidationForInput(
                    inputEl,
                    self._formatValidationMessage(msgs.min, {min: minVal})
                );
                return false;
            }

            if (maxVal !== null && n > maxVal) {
                self._setValidationForInput(
                    inputEl,
                    self._formatValidationMessage(msgs.max, {max: maxVal})
                );
                return false;
            }

            return true;
        };

        /**
         * Check every numeric field of the settings page and mark the invalid ones.
         *
         * @returns {Element[]} The invalid fields.
         */
        self._checkNumberInputs = () => {
            var $root = self._getSettingsDialogRoot();
            // The fields stay empty until the page is bound.
            if (!$root?.data("tempEtaKoBound")) {
                return [];
            }
            return $root
                .find('input[type="number"]')
                .get()
                .filter((inputEl) => !self._validateNumberInput(inputEl));
        };

        /**
         * Open the settings page and tab of a field and put the cursor into it.
         *
         * @param {Element} inputEl - Input element.
         */
        self._showSettingsInput = (inputEl) => {
            var pane = inputEl.closest(".tab-pane");
            self.settingsViewModel.selectTab("settings_plugin_temp_eta");
            $("#temp_eta_settings_tabs").find(`a[href="#${pane.id}"]`).tab("show");
            inputEl.focus();
        };

        /**
         * Keep the save button from working while a number is invalid. OctoPrint's
         * `onSettingsBeforeSave` cannot do that, its result is ignored.
         *
         * @param {Event} event - Click in the settings dialog.
         */
        self._blockInvalidSave = (event) => {
            if (!event.target.closest('[data-test-id="settings-save"]')) {
                return;
            }
            var invalid = self._checkNumberInputs();
            if (!invalid.length) {
                return;
            }
            event.stopPropagation();
            var msgs = self._getValidationMessages();
            _notify("error", msgs.title, msgs.fix);
            self._showSettingsInput(invalid[0]);
        };

        /**
         * Validate numeric inputs live while the user types and before saving.
         *
         * @param {Element} rootEl - Settings container.
         */
        self._installSettingsValidationHandlers = (rootEl) => {
            if (!rootEl) {
                return;
            }
            var $root = $(rootEl); // nosemgrep: jquery-insecure-selector
            if ($root.data("tempEtaValidationBound")) {
                return;
            }
            $root.data("tempEtaValidationBound", true);

            $root.on("input change blur", 'input[type="number"]', function () {
                self._validateNumberInput(this);
            });
            // Capture the click, so it can be stopped before it reaches the button.
            rootEl
                .closest("#settings_dialog")
                ?.addEventListener("click", self._blockInvalidSave, true);
        };

        /** Bind the settings template, retrying while OctoPrint is still injecting it. */
        self._bindSettingsWithRetry = () => {
            // The settings content is injected lazily; retry a few times to catch it.
            var attempts = 0;
            var maxAttempts = 60;
            var delayMs = 100;

            /**
             * Try to bind the settings template; schedule another attempt if not done
             * yet.
             */
            var tick = () => {
                attempts += 1;
                self._bindSettingsIfNeeded();

                var $root = self._getSettingsDialogRoot();
                if ($root?.data("tempEtaKoBound")) {
                    return;
                }

                if (attempts < maxAttempts) {
                    window.setTimeout(tick, delayMs);
                }
            };

            tick();
        };

        /**
         * Bind an element that may appear later, once, retrying until it exists.
         *
         * @param {string} selector - Element selector.
         * @param {string} dataFlag - Data attribute that marks the element as bound.
         * @param {number} [maxAttempts] - Retries, default 10.
         * @param {number} [delayMs] - Delay between retries, default 100 ms.
         */
        self._bindElementOnce = (selector, dataFlag, maxAttempts, delayMs) => {
            var attempts = 0;
            var maxA = typeof maxAttempts === "number" ? maxAttempts : 10;
            var delay = typeof delayMs === "number" ? delayMs : 100;

            /** Bind the element once it exists; retry until the attempts are used up. */
            var tick = () => {
                attempts += 1;

                var $root = $(selector); // nosemgrep: jquery-insecure-selector
                if ($root.length) {
                    var el = $root.get(0);
                    if (!$(el).data(dataFlag)) {
                        // Avoid "You cannot apply bindings multiple times to the same
                        // element": OctoPrint may already have bound this element (e.g.
                        // via the viewmodel's `elements` list, or a custom_bindings
                        // container binding). ko.dataFor() returns a context only for
                        // nodes KO has already bound, so treat that as "already bound"
                        // and just mark our flag instead of re-applying.
                        var alreadyBound = false;
                        try {
                            alreadyBound = ko.dataFor(el) !== undefined;
                        } catch (_e) {
                            alreadyBound = false;
                        }

                        if (alreadyBound) {
                            $(el).data(dataFlag, true);
                        } else {
                            try {
                                ko.applyBindings(self, el);
                                $(el).data(dataFlag, true);
                            } catch (_e) {
                                // Best effort; nothing to recover here.
                            }
                        }
                    }
                    if ($(el).data(dataFlag)) {
                        return;
                    }
                }

                if (attempts < maxA) {
                    window.setTimeout(tick, delay);
                }
            };

            tick();
        };

        /** Bind the sidebar wrapper lazily, because OctoPrint may inject it after binding. */
        self._ensureSidebarBound = () => {
            // Sidebar DOM can be injected after the initial viewmodel binding;
            // bind it lazily and only once. Bind the OctoPrint-generated wrapper
            // (id="sidebar_plugin_temp_eta") — our inner content div
            // (id="sidebar_plugin_temp_eta_content") lives inside that binding
            // context via foreach and must NOT be bound separately, or its
            // bindings freeze (duplicate-id / nested applyBindings conflict).
            self._bindElementOnce(
                "#sidebar_plugin_temp_eta",
                "tempEtaKoBoundSidebar",
                10,
                200
            );
        };

        /** `_ensureSidebarBound`, at most once per short interval. */
        self._throttledEnsureSidebarBound = (() => {
            var last = 0;
            return () => {
                var now = Date.now();
                if (now - last < 1000) {
                    return;
                }
                last = now;
                self._ensureSidebarBound();
                self._applyComponentVisibility();
            };
        })();

        // Dynamic storage for all heaters
        // Maps heater name to {eta, actual, target} observables
        self.heaters = ko.observableArray([]);
        self.heaterData = {}; // Maps heater name to {eta, actual, target}
        // True while "Hide ETA while printing" holds the countdowns back.
        self.etaHidden = ko.observable(false);

        /**
         * Reads the setting directly: `_pluginSettings` logs itself, so asking it here
         * would never end.
         *
         * @returns {boolean} True when the plugin's debug logging setting is on.
         */
        self._isFrontendDebugEnabled = () =>
            readKoBool(self.settings?.plugins?.temp_eta?.debug_logging, false);

        /** Log to the browser console when debug logging is on, rate-limited per key. */
        self._debugLog = (() => {
            var lastByKey = {};
            return (key, message, payload, minIntervalMs) => {
                if (!self._isFrontendDebugEnabled()) {
                    return;
                }

                var now = Date.now();
                var last = lastByKey[key] || 0;
                var interval = typeof minIntervalMs === "number" ? minIntervalMs : 30000;
                if (now - last < interval) {
                    return;
                }
                lastByKey[key] = now;

                try {
                    if (payload !== undefined) {
                        console.debug(message, payload);
                    } else {
                        console.debug(message);
                    }
                } catch (_e) {
                    // Best effort; nothing to recover here.
                }
            };
        })();

        // Extended settings: sound alerts
        self.soundBlocked = ko.observable(false);
        self._audioContext = null;
        self._soundLastPlayedByKey = {};

        /**
         * The MQTT settings tab, shared with other plugins (temp_eta-mqtt.js).
         *
         * @returns {string[]} Heaters of the current printer profile for the MQTT tab.
         */
        self._mqttHeaters = () => {
            var profile = null;
            try {
                profile = ko.unwrap(self.printerProfiles?.currentProfileData);
            } catch (_e) {
                profile = null;
            }
            var count = Number(ko.unwrap(profile?.extruder?.count)) || 1;
            var heaters = [];
            for (var i = 0; i < Math.max(1, count); i++) {
                heaters.push("tool" + i);
            }
            if (!profile || ko.unwrap(profile.heatedBed) !== false) {
                heaters.push("bed");
            }
            if (profile && ko.unwrap(profile.heatedChamber)) {
                heaters.push("chamber");
            }
            return heaters;
        };
        self.mqtt = TempETAMqtt.createSettings(ko, {
            /** Return the plugin settings view model. */
            settings: () => self._pluginSettings(),
            keys: {
                enabled: "mqtt_enabled",
                base: "mqtt_base_topic",
                append: "mqtt_append_instance",
                instance: "mqtt_instance_name",
                qos: "mqtt_qos",
                retain: "mqtt_retain",
                interval: "mqtt_publish_interval",
                discovery: "mqtt_discovery_enabled",
                prefix: "mqtt_discovery_prefix"
            },
            /** List the MQTT topics the plugin publishes, for display in the settings. */
            topics: () => {
                var entries = self._mqttHeaters().map((heater) => ({
                    suffix: heater + "/eta",
                    note: heater
                }));
                entries.push({
                    suffix: "+/state_change",
                    note: gettext("state changes of every heater")
                });
                entries.push({
                    suffix: "status",
                    note: gettext("online / offline, always retained")
                });
                return entries;
            },
            // The whole tab follows the plugin's own on/off switch.
            /** Return whether the plugin is enabled. */
            available: () => Boolean(ko.unwrap(self._pluginSettings()?.enabled)),
            /** Fetch the MQTT status from the plugin's simple API. */
            fetchStatus: () =>
                new Promise((resolve, reject) => {
                    if (!window.OctoPrint || !OctoPrint.simpleApiGet) {
                        reject(new Error("OctoPrint client not available"));
                        return;
                    }
                    OctoPrint.simpleApiGet("temp_eta")
                        .done((response) =>
                            resolve({
                                status: response?.mqtt_status || null,
                                instancePlaceholder:
                                    response?.mqtt_instance_placeholder || ""
                            })
                        )
                        .fail(reject);
                }),
            product: "TempETA",
            defaults: {base: "octoprint/temp_eta", prefix: "homeassistant"},
            interval: {min: 0.1, max: 60, step: 0.1},
            gettext: gettext
        });

        /**
         * @returns {string} `bands` (by remaining time) or `status` (fixed colours per state).
         */
        self._getColorMode = () => {
            var ps = self._pluginSettings();
            if (!ps?.color_mode) {
                return "bands";
            }
            try {
                var mode =
                    typeof ps.color_mode === "function" ? ps.color_mode() : ps.color_mode;
                return mode === "status" ? "status" : "bands";
            } catch (_e) {
                return "bands";
            }
        };

        /**
         * Read a string from a value or observable.
         *
         * @param {*} value - Value or observable.
         * @param {string} defaultValue - Returned for empty values.
         * @returns {string} The string.
         */
        self._readKoString = (value, defaultValue) => {
            try {
                if (typeof value === "function") {
                    value = value();
                }
            } catch (_e) {
                value = null;
            }
            if (typeof value === "string" && value.length) {
                return value;
            }
            return defaultValue;
        };

        /**
         * Read a CSS custom property (with fallback). Used so the Flot chart,
         * which paints onto a <canvas> that CSS cannot reach, can pick up the
         * theme-agnostic grid/label colours defined in temp_eta.less.
         *
         * @param {string} name - CSS custom property, e.g. `--temp-eta-grid`.
         * @param {string} fallback - Returned when the property is not set.
         * @returns {string} Colour value.
         */
        self._readCssVar = (name, fallback) => {
            try {
                var root = document?.documentElement;
                if (!root || !window.getComputedStyle) {
                    return fallback;
                }
                var v = window.getComputedStyle(root).getPropertyValue(name);
                v = (v || "").trim();
                return v || fallback;
            } catch (_e) {
                return fallback;
            }
        };

        /**
         * Resolve the configured status colors (with sensible fallbacks). Used
         * for the historical chart line color so it follows the user's theme.
         *
         * @returns {Object} Colours for `heating`, `cooling` and `idle`.
         */
        self._getStatusColors = () => {
            var ps = self._pluginSettings();
            return {
                heating: self._readKoString(ps?.color_heating, "#5cb85c"),
                cooling: self._readKoString(ps?.color_cooling, "#337ab7"),
                idle: self._readKoString(ps?.color_idle, "#777777")
            };
        };

        /** Write the configured status colours into CSS custom properties. */
        self._applyStatusColorVariables = () => {
            var ps = self._pluginSettings();
            if (!ps) {
                return;
            }

            try {
                var heating = self._readKoString(ps.color_heating, "#5cb85c");
                var cooling = self._readKoString(ps.color_cooling, "#337ab7");
                var idle = self._readKoString(ps.color_idle, "#777777");
                var root = document?.documentElement;
                if (!root?.style) {
                    return;
                }

                root.style.setProperty("--temp-eta-color-heating", heating);
                root.style.setProperty("--temp-eta-color-cooling", cooling);
                root.style.setProperty("--temp-eta-color-idle", idle);
            } catch (_e) {
                // ignore
            }
        };

        /** Re-apply the status colours whenever the colour settings change. */
        self._setupExtendedSettingsSubscriptions = () => {
            var ps = self._pluginSettings();
            if (!ps) {
                self._applyStatusColorVariables();
                return;
            }

            ["color_mode", "color_heating", "color_cooling", "color_idle"].forEach(
                (key) => {
                    try {
                        var obs = ps[key];
                        if (obs && typeof obs.subscribe === "function") {
                            obs.subscribe(self._applyStatusColorVariables);
                        }
                    } catch (_e) {
                        // Best effort; nothing to recover here.
                    }
                }
            );

            self._applyStatusColorVariables();
        };

        /**
         * Return a translated string from the i18n element, or the fallback.
         *
         * @param {string} attrName - Data attribute holding the string.
         * @param {string} fallback - Text used when the attribute is missing.
         * @returns {string} The translated or fallback text.
         */
        self._i18nAttrOr = (attrName, fallback) => {
            try {
                return _attrOr($("#temp_eta_i18n"), attrName, fallback);
            } catch (_e) {
                return fallback;
            }
        };

        /**
         * @returns {boolean} True when sound alerts are switched on.
         */
        self._isSoundEnabled = () => {
            var ps = self._pluginSettings();
            if (!ps) {
                return false;
            }
            if (!readKoBool(ps.enabled, true)) {
                return false;
            }
            return readKoBool(ps.sound_enabled, false);
        };

        /**
         * @returns {boolean} True when toast notifications are switched on.
         */
        self._isNotificationEnabled = () => {
            var ps = self._pluginSettings();
            if (!ps) {
                return false;
            }
            if (!readKoBool(ps.enabled, true)) {
                return false;
            }
            return readKoBool(ps.notification_enabled, false);
        };

        /**
         * @param {string} eventKey - `target_reached` or `cooldown_finished`.
         * @returns {boolean} True when this event shows a toast.
         */
        self._isNotificationEventEnabled = (eventKey) => {
            var ps = self._pluginSettings();
            if (!ps) {
                return false;
            }
            if (eventKey === "target_reached") {
                return readKoBool(ps.notification_target_reached, false);
            }
            if (eventKey === "cooldown_finished") {
                return readKoBool(ps.notification_cooldown_finished, false);
            }
            return false;
        };

        /**
         * @returns {number} How long a toast stays, in milliseconds.
         */
        self._getNotificationTimeoutMs = () => {
            var ps = self._pluginSettings();
            var s = 6.0;
            if (ps) {
                s = readKoNumber(ps.notification_timeout_s, 6.0);
            }
            if (!Number.isFinite(s) || s <= 0) {
                s = 6.0;
            }
            return Math.max(1000, Math.min(60000, s * 1000.0));
        };

        /**
         * @returns {number} Minimum time between two toasts, in milliseconds.
         */
        self._getNotificationMinIntervalMs = () => {
            var ps = self._pluginSettings();
            var s = 10.0;
            if (ps) {
                s = readKoNumber(ps.notification_min_interval_s, 10.0);
            }
            if (!Number.isFinite(s) || s < 0) {
                s = 10.0;
            }
            return s * 1000.0;
        };

        /**
         * Show a toast for a heater event, respecting the settings and the rate limit.
         *
         * @param {string} heaterName - Heater id, e.g. `bed`.
         * @param {string} eventKey - `target_reached` or `cooldown_finished`.
         * @param {number} displayTargetC - Target shown in the message, in °C.
         */
        self._notifyEvent = (heaterName, eventKey, displayTargetC) => {
            if (!self._isNotificationEnabled()) {
                return;
            }
            if (!self._isNotificationEventEnabled(eventKey)) {
                return;
            }

            var nowMs = Date.now();
            var k = `${String(heaterName)}:${String(eventKey)}`;
            var last = self._notificationLastShownByKey[k] || 0;
            var minIntervalMs = self._getNotificationMinIntervalMs();
            if (nowMs - last < minIntervalMs) {
                return;
            }
            self._notificationLastShownByKey[k] = nowMs;

            var pluginTitle = self._i18nAttrOr(
                "data-notify-plugin-title",
                "Temperature ETA"
            );
            var heaterLabel = self.getHeaterLabel(heaterName);
            var targetText = self.formatTempDisplay(displayTargetC);

            var type = "info";
            var title = pluginTitle;
            var tpl = "";
            var toastClass = "temp-eta-toast-generic";

            if (eventKey === "target_reached") {
                type = "success";
                toastClass = "temp-eta-toast-target";
                title = self._i18nAttrOr(
                    "data-notify-target-reached-title",
                    "Target reached"
                );
                tpl = self._i18nAttrOr(
                    "data-notify-target-reached-text",
                    "{heater}: reached {target}"
                );
            } else if (eventKey === "cooldown_finished") {
                type = "info";
                toastClass = "temp-eta-toast-cooldown";
                title = self._i18nAttrOr(
                    "data-notify-cooldown-finished-title",
                    "Cooldown finished"
                );
                tpl = self._i18nAttrOr(
                    "data-notify-cooldown-finished-text",
                    "{heater}: cooled down to {target}"
                );
            }

            var text = String(tpl)
                .replace("{heater}", String(heaterLabel))
                .replace("{target}", String(targetText));

            _toast(type, title, text, self._getNotificationTimeoutMs(), toastClass);
        };

        /**
         * @param {string} eventKey - `target_reached` or `cooldown_finished`.
         * @returns {boolean} True when this event plays a sound.
         */
        self._isSoundEventEnabled = (eventKey) => {
            var ps = self._pluginSettings();
            if (!ps) {
                return false;
            }
            if (eventKey === "target_reached") {
                return readKoBool(ps.sound_target_reached, false);
            }
            if (eventKey === "cooldown_finished") {
                return readKoBool(ps.sound_cooldown_finished, false);
            }
            return false;
        };

        /**
         * @returns {number} Volume between 0 and 1.
         */
        self._getSoundVolume = () => {
            var ps = self._pluginSettings();
            var v = 0.5;
            if (ps) {
                v = readKoNumber(ps.sound_volume, 0.5);
            }
            if (!Number.isFinite(v)) {
                v = 0.5;
            }
            return Math.max(0, Math.min(1, v));
        };

        /**
         * @returns {number} Minimum time between two sounds, in milliseconds.
         */
        self._getSoundMinIntervalMs = () => {
            var ps = self._pluginSettings();
            var s = 10.0;
            if (ps) {
                s = readKoNumber(ps.sound_min_interval_s, 10.0);
            }
            if (!Number.isFinite(s) || s < 0) {
                s = 10.0;
            }
            return s * 1000.0;
        };

        /**
         * Create the Web Audio context on first use.
         *
         * @returns {?AudioContext} The context, or null when unsupported.
         */
        self._ensureAudioContext = () => {
            if (self._audioContext) {
                return self._audioContext;
            }
            var Ctx = window.AudioContext || window.webkitAudioContext;
            if (!Ctx) {
                return null;
            }
            try {
                self._audioContext = new Ctx();
                return self._audioContext;
            } catch (_e) {
                return null;
            }
        };

        /**
         * Build the URL of a sound file shipped with the plugin.
         *
         * @param {string} fileName - File in `static/sounds/`.
         * @returns {string} URL.
         */
        self._getStaticSoundUrl = (fileName) => {
            // Prefer OctoPrint's helper if available; fall back to a relative URL.
            // Static files are served from /plugin/<identifier>/static/...
            try {
                if (window.OctoPrint && typeof OctoPrint.getBlueprintUrl === "function") {
                    var base = OctoPrint.getBlueprintUrl("temp_eta");
                    if (base && base.charAt(base.length - 1) !== "/") {
                        base += "/";
                    }
                    return `${base}static/sounds/${encodeURIComponent(fileName)}`;
                }
            } catch (_e) {
                // ignore
            }

            return `/plugin/temp_eta/static/sounds/${encodeURIComponent(fileName)}`;
        };

        /**
         * Play a sound file; browsers may block this until the user has interacted with the page.
         *
         * @param {string} fileName - File in `static/sounds/`.
         * @returns {boolean} False when playback could not start.
         */
        self._playSoundFile = (fileName) => {
            // HTMLAudio playback. This may be blocked by autoplay policies.
            try {
                var url = self._getStaticSoundUrl(fileName);
                var a = new Audio(url);
                a.volume = self._getSoundVolume();
                var p = a.play();
                if (p && typeof p.catch === "function") {
                    p.catch(() => {
                        self.soundBlocked(true);
                        // Fallback to WebAudio beep (still may require interaction).
                        self._playBeep({});
                    });
                }
            } catch (_e) {
                self._playBeep({});
            }
        };

        /**
         * Play a short generated beep through Web Audio, the fallback when files cannot play.
         *
         * @param {Object} [opts] - Options such as `force` and `volume`.
         */
        self._playBeep = (opts) => {
            var options = opts || {};
            var force = !!options.force;
            var volume =
                typeof options.volume === "number"
                    ? options.volume
                    : self._getSoundVolume();

            if (!force && !self._isSoundEnabled()) {
                return;
            }

            var ctx = self._ensureAudioContext();
            if (!ctx) {
                return;
            }

            var resumePromise = null;
            try {
                if (ctx.state === "suspended" && typeof ctx.resume === "function") {
                    resumePromise = ctx.resume();
                }
            } catch (_e) {
                resumePromise = null;
            }

            /** Play a short beep unless the audio context is still suspended. */
            var doBeep = () => {
                try {
                    if (ctx.state === "suspended") {
                        self.soundBlocked(true);
                        return;
                    }

                    self.soundBlocked(false);

                    var now = ctx.currentTime;
                    var osc = ctx.createOscillator();
                    var gain = ctx.createGain();
                    osc.type = "sine";
                    osc.frequency.value = 880;

                    var v = Math.max(0, Math.min(1, volume));
                    gain.gain.setValueAtTime(0.0001, now);
                    gain.gain.exponentialRampToValueAtTime(
                        Math.max(0.0002, v),
                        now + 0.02
                    );
                    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.14);

                    osc.connect(gain);
                    gain.connect(ctx.destination);

                    osc.start(now);
                    osc.stop(now + 0.15);
                } catch (_e) {
                    // ignore
                }
            };

            if (resumePromise && typeof resumePromise.then === "function") {
                resumePromise
                    .then(() => {
                        doBeep();
                    })
                    .catch(() => {
                        self.soundBlocked(true);
                    });
            } else {
                doBeep();
            }
        };

        /**
         * Play the sound for a heater event, respecting the settings and the rate limit.
         *
         * @param {string} heaterName - Heater id.
         * @param {string} eventKey - `target_reached` or `cooldown_finished`.
         */
        self._playSoundEvent = (heaterName, eventKey) => {
            var nowMs = Date.now();
            var k = `${String(heaterName)}:${String(eventKey)}`;
            var last = self._soundLastPlayedByKey[k] || 0;
            var minIntervalMs = self._getSoundMinIntervalMs();
            if (nowMs - last < minIntervalMs) {
                return;
            }
            self._soundLastPlayedByKey[k] = nowMs;

            if (eventKey === "target_reached") {
                self._playSoundFile("heating_done.wav");
                return;
            }
            if (eventKey === "cooldown_finished") {
                self._playSoundFile("cooling_done.wav");
                return;
            }

            self._playBeep({});
        };

        /**
         * Settings button: play the test sound, regardless of the master switch, so the
         * browser unlocks audio playback.
         */
        self.testSound = () => {
            // The test button should work regardless of master enable state to help
            // browsers unlock audio playback on user interaction.
            try {
                self.soundBlocked(false);
            } catch (_e) {
                // Best effort; nothing to recover here.
            }

            // Try the file-based sound first; it will fall back to WebAudio.
            self._playSoundFile("heating_done.wav");
        };

        /** Settings button: show a sample toast. */
        self.testNotification = () => {
            var title = self._i18nAttrOr(
                "data-notify-target-reached-title",
                "Target reached"
            );
            var tpl = self._i18nAttrOr(
                "data-notify-target-reached-text",
                "{heater}: reached {target}"
            );
            // Use the same heater-label/temperature formatting as real
            // notifications so the sample honors the user's unit settings.
            var heaterLabel = self.getHeaterLabel("tool0");
            var targetText = self.formatTempDisplay(200);
            var text = String(tpl)
                .replace("{heater}", String(heaterLabel))
                .replace("{target}", String(targetText));
            _toast(
                "success",
                title,
                text,
                self._getNotificationTimeoutMs(),
                "temp-eta-toast-target"
            );
        };

        self._notificationLastShownByKey = {};

        /**
         * Read a boolean from a value or observable.
         *
         * @param {*} value - Value or observable.
         * @param {boolean} defaultValue - Returned when unreadable.
         * @returns {boolean} The value.
         */
        function readKoBool(value, defaultValue) {
            try {
                if (typeof value === "function") {
                    return !!value();
                }
                if (value === undefined || value === null) {
                    return !!defaultValue;
                }
                if (value === true || value === false) {
                    return value;
                }
                if (typeof value === "string") {
                    var v = value.toLowerCase();
                    if (v === "true" || v === "1") return true;
                    if (v === "false" || v === "0") return false;
                }
                if (typeof value === "number") {
                    return value === 1;
                }
            } catch (_e) {
                // Best effort; nothing to recover here.
            }
            return !!defaultValue;
        }

        /**
         * Read a finite number from a value or observable.
         *
         * @param {*} value - Value or observable.
         * @param {number} defaultValue - Returned when unreadable.
         * @returns {number} The value.
         */
        function readKoNumber(value, defaultValue) {
            try {
                var v = value;
                if (typeof v === "function") {
                    v = v();
                }
                if (v === undefined || v === null || v === "") {
                    return defaultValue;
                }
                var n = parseFloat(v);
                if (!Number.isFinite(n)) {
                    return defaultValue;
                }
                return n;
            } catch (_e) {
                // Best effort; nothing to recover here.
            }
            return defaultValue;
        }

        /**
         * Return the plugin's settings observables, preferring a fresh settings root because
         * OctoPrint may replace it after saving.
         *
         * @returns {?Object} `settings.plugins.temp_eta`.
         */
        self._pluginSettings = () => {
            try {
                // IMPORTANT: prefer a fresh settings root (OctoPrint may replace the
                // settings object after save/reload). However, some OctoPrint setups
                // momentarily expose an empty settings structure while reloading.
                // For UI features like the historical graph, fall back to the last
                // known settings object if it still looks valid.
                var root = self._resolveSettingsRoot();
                var ps = root?.plugins?.temp_eta;
                var source = "fresh";

                if (
                    !ps &&
                    self.settings &&
                    self.settings.plugins &&
                    self.settings.plugins.temp_eta
                ) {
                    ps = self.settings.plugins.temp_eta;
                    source = "fallback";
                }

                if (ps && root?.plugins) {
                    self.settings = root;
                }

                // Debug once in a while to diagnose cases where the settings root is
                // temporarily missing and would disable features like the historical graph.
                // This logs to the browser console only (controlled by debug_logging).
                try {
                    var dbg = {
                        source: source,
                        hasFreshPlugins: !!root?.plugins,
                        hasFallbackPlugins: !!self.settings?.plugins,
                        show_historical_graph: ps
                            ? readKoBool(ps.show_historical_graph, null)
                            : null
                    };
                    self._debugLog(
                        "settings_graph",
                        "[TempETA] Settings snapshot",
                        dbg,
                        60000
                    );
                } catch (_e) {
                    // Best effort; nothing to recover here.
                }

                return ps;
            } catch (_e) {
                return null;
            }
        };

        /**
         * @param {string} component - `navbar`, `sidebar` or `tab`.
         * @returns {boolean} True when that placement is switched on.
         */
        self.isComponentEnabled = (component) => {
            var ps = self._pluginSettings();
            if (!ps) {
                return true;
            }

            var pluginEnabled = readKoBool(ps.enabled, true);
            if (!pluginEnabled) {
                return false;
            }

            if (component === "sidebar") {
                return readKoBool(ps.show_in_sidebar, true);
            }
            if (component === "navbar") {
                return readKoBool(ps.show_in_navbar, true);
            }
            if (component === "tab") {
                return readKoBool(ps.show_in_tab, true);
            }

            return true;
        };

        /**
         * @returns {boolean} True when progress bars are shown.
         */
        self.isProgressBarsEnabled = () => {
            var ps = self._pluginSettings();
            if (!ps) {
                return true;
            }

            var pluginEnabled = readKoBool(ps.enabled, true);
            if (!pluginEnabled) {
                return false;
            }

            return readKoBool(ps.show_progress_bars, true);
        };

        /**
         * @returns {boolean} True when the history graph is switched on.
         */
        self.isHistoricalGraphEnabled = () => {
            var ps = self._pluginSettings();
            if (!ps) {
                return false;
            }

            var pluginEnabled = readKoBool(ps.enabled, true);
            if (!pluginEnabled) {
                return false;
            }

            return readKoBool(ps.show_historical_graph, false);
        };

        /**
         * @returns {number} Time span of the history graph, in seconds.
         */
        self.getHistoricalGraphWindowSeconds = () => {
            var ps = self._pluginSettings();
            var seconds = 180;
            if (ps) {
                seconds = readKoNumber(ps.historical_graph_window_seconds, 180);
            }

            // Clamp to a reasonable range to prevent runaway memory usage.
            if (!Number.isFinite(seconds)) {
                seconds = 180;
            }
            seconds = Math.max(30, Math.min(1800, seconds));
            return seconds;
        };

        /**
         * @param {Object} heater - Heater model.
         * @returns {boolean} True when the graph for this heater has data to show.
         */
        self.isHistoricalGraphVisible = (heater) => {
            if (!self.isHistoricalGraphEnabled()) {
                return false;
            }

            if (!heater?.actual || !heater.target) {
                return false;
            }

            var actual = parseFloat(heater.actual());
            var target = parseFloat(heater.target());
            if (!Number.isFinite(actual) || !Number.isFinite(target)) {
                return false;
            }

            // Only show if we have at least a couple of points recorded.
            var hist = heater._history || [];
            var start = heater._historyStart || 0;
            if (hist.length - start < 2) {
                return false;
            }

            return true;
        };

        /**
         * Add a sample to a heater's client-side graph buffer, pruned to the graph window.
         *
         * @param {Object} heaterObj - Heater model.
         * @param {number} tsSec - Sample time in epoch seconds.
         * @param {number} actualC - Measured temperature in °C.
         * @param {?number} targetC - Target temperature in °C.
         */
        self._recordHeaterHistory = (heaterObj, tsSec, actualC, targetC) => {
            if (!heaterObj) {
                return;
            }

            if (!heaterObj._history) {
                heaterObj._history = [];
            }

            if (!heaterObj._historyStart) {
                heaterObj._historyStart = 0;
            }

            // Only record when the feature is enabled.
            if (!self.isHistoricalGraphEnabled()) {
                heaterObj._history = [];
                heaterObj._historyStart = 0;
                return;
            }

            if (
                !Number.isFinite(tsSec) ||
                !Number.isFinite(actualC) ||
                !Number.isFinite(targetC)
            ) {
                return;
            }

            heaterObj._history.push({t: tsSec, a: actualC, tg: targetC});

            // Prune to configured window (keep a small margin).
            var windowSec = self.getHistoricalGraphWindowSeconds();
            var cutoff = tsSec - windowSec - 5;

            // Avoid O(n) shift() in a hot path by keeping a moving start index.
            var hist = heaterObj._history;
            var start = heaterObj._historyStart || 0;
            while (start < hist.length && hist[start].t < cutoff) {
                start++;
            }

            // Compact occasionally to keep memory bounded.
            if (start > 0 && (start > 200 || start > hist.length / 2)) {
                heaterObj._history = hist.slice(start);
                heaterObj._historyStart = 0;
            } else {
                heaterObj._historyStart = start;
            }

            // Hard cap as a safety net (shouldn't be hit in normal operation).
            var activeLen = heaterObj._history.length - (heaterObj._historyStart || 0);
            if (activeLen > 5000) {
                heaterObj._history = heaterObj._history.slice(-5000);
                heaterObj._historyStart = 0;
            }
        };

        /**
         * Clear all graph buffers, e.g. after the history was reset on the server.
         *
         * @param {Object} [info] - Details of the reset message.
         */
        self._resetHistoricalGraphState = (info) => {
            var heaterKeys = [];
            try {
                heaterKeys = Object.keys(self.heaterData || {});
            } catch (_e) {
                heaterKeys = [];
            }

            for (var i = 0; i < heaterKeys.length; i++) {
                var heaterName = heaterKeys[i];
                var h = self.heaterData[heaterName];
                if (h) {
                    h._history = [];
                    h._historyStart = 0;
                    h._lastGraphRenderMs = 0;
                }

                // Best-effort clear of the currently visible Flot chart.
                try {
                    self._renderHistoricalGraph(h);
                } catch (_e) {
                    // ignore
                }
            }

            self._debugLog(
                "history_reset",
                "[TempETA] Cleared historical graph state",
                info,
                5000
            );
        };

        // Cache of live Flot plot objects, keyed by heater name, so repeated
        // renders reuse setData()/draw() instead of re-instantiating the plot.
        self._flotPlots = {};

        /**
         * Decide whether a heater is still heating; idle covers no target and at or above target.
         *
         * @param {?number} etaValue - Current ETA.
         * @param {number} actualC - Measured temperature in °C.
         * @param {number} targetC - Target in °C.
         * @returns {boolean} True while heating.
         */
        self._isHeaterHeatingNow = (etaValue, actualC, targetC) => {
            // "Idle" in the UI should cover: no active target or already at/above target.
            // Use a small epsilon to avoid flicker around the target.
            var eps = 0.3;
            if (!Number.isFinite(actualC) || !Number.isFinite(targetC) || targetC <= 0) {
                return false;
            }
            if (self.isETAVisible(etaValue)) {
                return true;
            }
            return targetC - actualC > eps;
        };

        /**
         * Decide whether a heater that is off has cooled down to its goal. Uses the same
         * limits as the backend: in threshold mode the hysteresis is added to the goal,
         * in ambient mode the goal already contains it.
         *
         * @param {number} actualC - Measured temperature in °C.
         * @param {?number} goalC - Cool-down goal in °C.
         * @param {?string} mode - `threshold` or `ambient`.
         * @returns {boolean} True once the goal is reached.
         */
        self._isCooldownGoalReached = (actualC, goalC, mode) => {
            if (!Number.isFinite(actualC) || !Number.isFinite(goalC)) {
                return false;
            }
            var ps = self._pluginSettings();
            var band =
                mode === "ambient" || !ps
                    ? 0
                    : readKoNumber(ps.cooldown_hysteresis_c, 1.0);
            return actualC <= goalC + band;
        };

        /**
         * Convert a stored °C value into the user's active display unit so the
         * Flot axis matches the rest of the plugin (°C or °F).
         *
         * @param {number} tempC - Temperature in °C.
         * @returns {?number} Value in the display unit, or null.
         */
        self._displayTemp = (tempC) => {
            if (!Number.isFinite(tempC)) {
                return null;
            }
            if (self._effectiveThresholdUnit() === "f") {
                return self._cToF(tempC);
            }
            return tempC;
        };

        /**
         * Text for a point of the graph, in the unit of its axis.
         *
         * @param {Object} heaterObj - Heater model with its graph buffer.
         * @param {number} tsMs - Time of the point in epoch milliseconds.
         * @returns {string[]} Local time, measured and, if set, target temperature;
         *     nothing for a point that is no longer in the buffer.
         */
        self._graphPointLines = (heaterObj, tsMs) => {
            var point = (heaterObj._history || []).find((p) => p.t * 1000 === tsMs);
            if (!point) {
                return [];
            }
            var rows = [[gettext("Measured temperature"), point.a]];
            if (point.tg > 0) {
                rows.push([gettext("Target temperature"), point.tg]);
            }
            var unit = self._effectiveThresholdUnit() === "f" ? "°F" : "°C";
            return [
                new Date(tsMs).toTimeString().slice(0, 8),
                ...rows.map(
                    ([label, tempC]) =>
                        `${label}: ${self._displayTemp(tempC).toFixed(1)}${unit}`
                )
            ];
        };

        // Point of the graph the mouse is on: heater, plot and position in the graph.
        self._graphPoint = null;

        /** Hide the box of the graph, e.g. when the mouse leaves the line. */
        self._hideGraphPoint = () => {
            self._graphPoint = null;
            $("#temp_eta_graph_tip").hide();
        };

        /**
         * Show the box at the point of the graph the mouse is on. The graph moves on with
         * every reading, so this runs again after each redraw to stay at the point.
         */
        self._placeGraphPoint = () => {
            var {heaterObj, plot, x, y} = self._graphPoint;
            var lines = self._graphPointLines(heaterObj, x);
            var at = plot.pointOffset({x: x, y: y});
            if (lines.length === 0 || at.left < plot.getPlotOffset().left) {
                self._hideGraphPoint(); // moved out of the graph
                return;
            }

            var tip = $("#temp_eta_graph_tip");
            if (tip.length === 0) {
                tip = $('<div id="temp_eta_graph_tip"></div>').appendTo("body");
            }
            tip.empty().append(lines.map((line) => $("<div></div>").text(line)));

            var chart = plot.getPlaceholder();
            var origin = chart.offset();
            // Right of the point, or left of it where the chart ends.
            var gap = 12;
            var left = at.left + gap;
            if (left + tip.outerWidth() > chart.outerWidth()) {
                left = at.left - gap - tip.outerWidth();
            }
            tip.css({
                left: origin.left + left,
                top: origin.top + at.top - gap - tip.outerHeight()
            }).show();
        };

        /**
         * Follow the mouse on a chart: Flot reports the nearest point of a line, or none.
         *
         * @param {Object} heaterObj - Heater model of the chart.
         * @param {HTMLElement} el - Element of the chart.
         */
        self._bindGraphPoint = (heaterObj, el) => {
            // nosemgrep: javascript.jquery.security.audit.jquery-insecure-selector.jquery-insecure-selector -- el is a DOM element from getElementById, not a user-controlled string
            $(el)
                .off("plothover.temp_eta")
                .on("plothover.temp_eta", (_event, _pos, item) => {
                    var plot = self._flotPlots[heaterObj.name];
                    if (!item || !plot) {
                        self._hideGraphPoint();
                        return;
                    }
                    var [x, y] = item.datapoint;
                    self._graphPoint = {heaterObj, plot, x, y};
                    self._placeGraphPoint();
                });
        };

        /**
         * Render (or update) the per-heater Flot temperature-history chart.
         * Replaces the previous hand-rolled SVG graph with OctoPrint's bundled
         * Flot library, matching the look of the OctoPrint-PandaBreath chart.
         *
         * @param {Object} heaterObj - Heater model with its graph buffer.
         */
        self._renderHistoricalGraph = (heaterObj) => {
            if (!heaterObj || !window.jQuery || typeof $.plot !== "function") {
                return;
            }

            // Throttle per heater to ~1Hz.
            var nowMs = Date.now();
            if (
                heaterObj._lastGraphRenderMs &&
                nowMs - heaterObj._lastGraphRenderMs < 900
            ) {
                return;
            }
            heaterObj._lastGraphRenderMs = nowMs;

            var pointShown = self._graphPoint?.heaterObj === heaterObj;
            var el = document.getElementById(`temp_eta_chart_${heaterObj.name}`);
            // Bail out if the chart is not in the DOM yet or has no size (e.g. the
            // history sub-tab has never been shown). A later call will succeed.
            if (!el || !el.offsetWidth || !el.offsetHeight) {
                if (pointShown) {
                    self._hideGraphPoint();
                }
                return;
            }

            if (!self.isHistoricalGraphVisible(heaterObj)) {
                if (pointShown) {
                    self._hideGraphPoint();
                }
                // Drop any stale plot so it doesn't linger when the heater goes idle.
                if (self._flotPlots[heaterObj.name]) {
                    try {
                        // nosemgrep: javascript.jquery.security.audit.jquery-insecure-selector.jquery-insecure-selector -- el is a DOM element from getElementById, not a user-controlled string
                        $(el).empty();
                    } catch (_e) {
                        // ignore
                    }
                    self._flotPlots[heaterObj.name] = null;
                }
                return;
            }

            var hist = heaterObj._history || [];
            var histStart = heaterObj._historyStart || 0;

            // Only plot points inside the configured time window.
            var windowSec = self.getHistoricalGraphWindowSeconds();
            var nowSec = hist[hist.length - 1].t;
            var minT = nowSec - windowSec;

            var actualSeries = [];
            var targetSeries = [];
            for (var i = histStart; i < hist.length; i++) {
                var p = hist[i];
                if (p.t < minT) {
                    continue;
                }
                var tsMs = p.t * 1000;
                var aDisp = self._displayTemp(p.a);
                if (aDisp !== null) {
                    actualSeries.push([tsMs, aDisp]);
                }
                if (Number.isFinite(p.tg) && p.tg > 0) {
                    var tgDisp = self._displayTemp(p.tg);
                    if (tgDisp !== null) {
                        targetSeries.push([tsMs, tgDisp]);
                    }
                }
            }

            if (actualSeries.length < 2) {
                return;
            }

            var statusColors = self._getStatusColors ? self._getStatusColors() : null;
            var actualColor = (statusColors && statusColors.heating) || "#d9534f";

            var series = [
                {
                    // Distinct multi-word labels avoid colliding with OctoPrint's
                    // own "Actual"/"Target" catalog entries.
                    label: gettext("Measured temperature"),
                    data: actualSeries,
                    color: actualColor,
                    lines: {show: true, lineWidth: 2, fill: 0.05}
                }
            ];
            if (targetSeries.length > 0) {
                // No dashes: the flot.dashes plugin is not guaranteed to be
                // loaded by OctoPrint, so a thin solid line keeps it portable.
                series.push({
                    label: gettext("Target temperature"),
                    data: targetSeries,
                    color: "#5bc0de",
                    lines: {show: true, lineWidth: 1}
                });
            }

            // Theme-agnostic grid/label colours. Flot draws the grid, axes and
            // tick labels onto the canvas, where CSS cannot reach, so feed it the
            // same translucent mid-grey used by the container in temp_eta.less.
            // This keeps the chart legible on the default theme, built-in dark
            // mode and third-party themes (Themeify) without per-theme rules.
            var gridColor = self._readCssVar(
                "--temp-eta-graph-grid",
                "rgba(127, 127, 127, 0.35)"
            );
            var labelColor = self._readCssVar(
                "--temp-eta-graph-label",
                "rgba(127, 127, 127, 0.9)"
            );
            // Leave the Flot plot area transparent (backgroundColor: null) so the
            // surrounding theme shows through: a light tint on the default theme,
            // the dark panel under built-in dark mode / Themeify. A translucent
            // fill painted by Flot rendered far too faint on OctoPrint 2.0's Flot
            // build (effective alpha ~22%), letting the bright canvas show; the CSS
            // container (.temp-eta-chart background) provides the subtle tint.

            var options = {
                xaxis: {
                    mode: "time",
                    timezone: "browser",
                    font: {color: labelColor}
                },
                yaxis: {
                    tickFormatter: (v) =>
                        `${Math.round(v)}${
                            self._effectiveThresholdUnit() === "f" ? "°F" : "°C"
                        }`,
                    font: {color: labelColor}
                },
                grid: {
                    borderWidth: 1,
                    hoverable: true,
                    color: gridColor,
                    backgroundColor: null
                },
                legend: {position: "nw", backgroundOpacity: 0}
            };

            try {
                var plot = self._flotPlots[heaterObj.name];
                if (plot && plot.getPlaceholder && plot.getPlaceholder()[0] === el) {
                    // Reuse the existing plot: cheaper than a full re-instantiation.
                    plot.setData(series);
                    plot.setupGrid();
                    plot.draw();
                    if (pointShown) {
                        self._placeGraphPoint();
                    }
                } else {
                    self._flotPlots[heaterObj.name] = $.plot(el, series, options);
                    self._bindGraphPoint(heaterObj, el);
                }
            } catch (_e) {
                // Flot can throw if the element is hidden or sized 0 between the
                // guard above and the draw; the next render call recovers.
                self._flotPlots[heaterObj.name] = null;
            }
        };

        /**
         * Format seconds into a human-readable countdown string.
         *
         * @param {number} seconds - Seconds until target (positive number)
         * @returns {string} Formatted ETA like "M:SS", or "H:MM:SS" for ETAs of
         *   an hour or more (long cool-downs), or "--:--" if unknown
         */
        self.formatETA = (seconds) => {
            if (!seconds || seconds <= 0) {
                return "--:--";
            }
            var total = Math.floor(seconds);
            var hours = Math.floor(total / 3600);
            var mins = Math.floor((total % 3600) / 60);
            var secs = total % 60;
            /**
             * Pad a number below ten with a leading zero.
             *
             * @param {number} n - Number to pad.
             * @returns {string} Two-digit number.
             */
            var pad = (n) => `${n < 10 ? "0" : ""}${n}`;
            if (hours > 0) {
                return `${hours}:${pad(mins)}:${pad(secs)}`;
            }
            return `${mins}:${pad(secs)}`;
        };

        /**
         * @returns {string} The temperature display setting; `octoprint` follows OctoPrint.
         */
        self._getTempDisplayMode = () => {
            var ps = self._pluginSettings();
            if (!ps?.temp_display) {
                return "octoprint";
            }
            try {
                if (typeof ps.temp_display === "function") {
                    return ps.temp_display() || "octoprint";
                }
                return ps.temp_display || "octoprint";
            } catch (_e) {
                return "octoprint";
            }
        };

        /**
         * @returns {boolean} OctoPrint's "show Fahrenheit too" appearance setting.
         */
        self._getShowFahrenheitAlso = () => {
            try {
                return (
                    self.settings?.appearance?.showFahrenheitAlso &&
                    typeof self.settings.appearance.showFahrenheitAlso === "function" &&
                    !!self.settings.appearance.showFahrenheitAlso()
                );
            } catch (_e) {
                return false;
            }
        };

        /**
         * Format a temperature in the display unit, like OctoPrint does.
         *
         * @param {number} temp - Temperature in °C.
         * @returns {string} Display text.
         */
        self.formatTempDisplay = (temp) => {
            // Prefer OctoPrint's helper if available to keep formatting consistent.
            var mode = self._getTempDisplayMode();
            var showF = false;
            if (mode === "cf") {
                showF = true;
            } else if (mode === "octoprint") {
                showF = self._getShowFahrenheitAlso();
            } else {
                showF = false;
            }

            if (typeof window.formatTemperature === "function") {
                // returnUnicode=true to avoid HTML entities in text bindings
                return window.formatTemperature(temp, showF, undefined, true);
            }

            // Fallback if helper isn't present for some reason.
            if (temp === undefined || temp === null || Number.isNaN(temp)) {
                return "--";
            }
            var c = Math.round(temp * 10) / 10;
            if (!showF) {
                return `${c}°C`;
            }
            var f = Math.round(((temp * 9) / 5 + 32) * 10) / 10;
            return `${c}°C (${f}°F)`;
        };

        /**
         * @param {number} celsius - Temperature in °C.
         * @returns {number} Temperature in °F.
         */
        self._cToF = (celsius) => (celsius * 9.0) / 5.0 + 32.0;

        /**
         * @param {number} fahrenheit - Temperature in °F.
         * @returns {number} Temperature in °C.
         */
        self._fToC = (fahrenheit) => ((fahrenheit - 32.0) * 5.0) / 9.0;

        /**
         * Delta conversions (used for settings like threshold_start which represent
         * a temperature difference, not an absolute temperature).
         *
         * @param {number} deltaC - Difference in °C.
         * @returns {number} Difference in °F.
         */
        self._cDeltaToF = (deltaC) => (deltaC * 9.0) / 5.0;

        /**
         * @param {number} deltaF - Difference in °F.
         * @returns {number} Difference in °C.
         */
        self._fDeltaToC = (deltaF) => (deltaF * 5.0) / 9.0;

        /**
         * @returns {string} `c` or `f`: the unit the heating threshold is entered in.
         */
        self._effectiveThresholdUnit = () => {
            var ps = self._pluginSettings();
            if (!ps?.threshold_unit) {
                return "c";
            }

            var raw =
                typeof ps.threshold_unit === "function"
                    ? ps.threshold_unit()
                    : ps.threshold_unit;
            if (raw === "octoprint") {
                var displayMode = self._getTempDisplayMode();
                if (displayMode === "cf") {
                    return "f";
                }
                if (displayMode === "octoprint" && self._getShowFahrenheitAlso()) {
                    return "f";
                }
                return "c";
            }
            return raw || "c";
        };

        self.thresholdUnitLabel = ko.pureComputed(() =>
            self._effectiveThresholdUnit() === "f" ? "(°F)" : "(°C)"
        );

        self.thresholdStartDisplay = ko.pureComputed({
            read: () => {
                var ps = self._pluginSettings();
                if (!ps?.threshold_start) {
                    return "";
                }

                var thresholdC = parseFloat(
                    typeof ps.threshold_start === "function"
                        ? ps.threshold_start()
                        : ps.threshold_start
                );
                if (!Number.isFinite(thresholdC)) {
                    return "";
                }

                if (self._effectiveThresholdUnit() === "f") {
                    return self._cDeltaToF(thresholdC).toFixed(1);
                }
                return thresholdC.toFixed(1);
            },
            write: (value) => {
                var ps = self._pluginSettings();
                if (!ps?.threshold_start || typeof ps.threshold_start !== "function") {
                    return;
                }

                // Keep a wrong entry as it is: it gets marked and stops the save.
                var numeric = parseFloat(value);
                if (!Number.isFinite(numeric)) {
                    ps.threshold_start("");
                    return;
                }

                var thresholdC =
                    self._effectiveThresholdUnit() === "f"
                        ? self._fDeltaToC(numeric)
                        : numeric;
                ps.threshold_start(parseFloat(thresholdC.toFixed(3)));
            }
        });

        /**
         * Handle incoming plugin messages delivered by OctoPrint's data updater.
         * @function TempETAViewModel#onDataUpdaterPluginMessage
         * @param {string} plugin - plugin identifier (should be "temp_eta")
         * @param {Object} data - plugin message payload
         * @param {string} data.type - message type (e.g. 'history_reset','settings_reset','heater_update')
         * @param {string} [data.heater] - heater id when applicable (e.g. 'tool0','bed')
         * @param {number} [data.eta] - ETA in seconds when provided
         * @param {string} [data.eta_kind] - kind of ETA ('linear','exponential',...)
         * @param {number|null} [data.cooldown_target]
         * @param {number|null} [data.actual]
         * @param {number|null} [data.target]
         * @returns {void}
         */
        self.onDataUpdaterPluginMessage = (plugin, data) => {
            if (plugin !== "temp_eta") {
                return;
            }

            if (data.type === "history_reset") {
                self._resetHistoricalGraphState(data);
                return;
            }

            if (data.type === "settings_reset") {
                try {
                    if (
                        self.settingsViewModel &&
                        typeof self.settingsViewModel.requestData === "function"
                    ) {
                        self.settingsViewModel.requestData();
                    }
                } catch (_e) {
                    // Ignore
                }
                // Ensure bindings are active if the dialog is open.
                self._bindSettingsIfNeeded();
                return;
            }

            if (data.type === "eta_update") {
                var heater = data.heater;
                var eta = data.eta;
                var etaHidden = data.eta_hidden === true;
                if (self.etaHidden() !== etaHidden) {
                    self.etaHidden(etaHidden);
                }
                var etaKind = data.eta_kind || null;
                var cooldownTarget =
                    data.cooldown_target !== undefined && data.cooldown_target !== null
                        ? parseFloat(data.cooldown_target)
                        : null;

                if (!self.heaterData[heater]) {
                    self.heaterData[heater] = {
                        name: heater,
                        eta: ko.observable(null),
                        etaKind: ko.observable(null),
                        actual: ko.observable(null),
                        target: ko.observable(null),
                        cooldownTarget: ko.observable(null),
                        startTemp: ko.observable(null),
                        startTarget: ko.observable(null),
                        _history: [],
                        _lastGraphRenderMs: 0,
                        _targetReachedNotifiedFor: null,
                        _targetReachedNotifiedForNotification: null,
                        _cooldownPending: false
                    };
                    self.heaters.push(self.heaterData[heater]);
                    self._debugLog(
                        `register_${heater}`,
                        "[TempETA] Registered new heater",
                        heater,
                        60000
                    );
                }

                // Capture previous state for sound/event transitions.
                var heaterObj = self.heaterData[heater];
                var prevEta = heaterObj.eta();
                var prevEtaKind = heaterObj.etaKind();
                var prevActual = heaterObj.actual ? parseFloat(heaterObj.actual()) : NaN;
                var prevTarget = heaterObj.target ? parseFloat(heaterObj.target()) : NaN;

                var prevCooldown = heaterObj.cooldownTarget
                    ? heaterObj.cooldownTarget()
                    : null;

                // Update heater data (avoid redundant KO notifications).
                heaterObj._etaUpdate = {eta: eta, at: Date.now()};
                if (prevEta !== eta) {
                    heaterObj.eta(eta);
                }
                if (prevEtaKind !== etaKind) {
                    heaterObj.etaKind(etaKind);
                }
                if (heaterObj.actual() !== data.actual) {
                    heaterObj.actual(data.actual);
                }
                if (heaterObj.target() !== data.target) {
                    heaterObj.target(data.target);
                }

                var normalizedCooldown =
                    cooldownTarget !== null && Number.isFinite(cooldownTarget)
                        ? cooldownTarget
                        : null;
                if (
                    prevCooldown !== normalizedCooldown &&
                    !(
                        Number.isFinite(prevCooldown) &&
                        Number.isFinite(normalizedCooldown) &&
                        Math.abs(prevCooldown - normalizedCooldown) < 1e-9
                    )
                ) {
                    heaterObj.cooldownTarget(normalizedCooldown);
                }

                // Track start temperature for progress bars.
                // We reset this when a new target is set (or the target changes), so
                // progress represents the fraction from startTemp -> target.
                var actualNow = parseFloat(data.actual);
                var targetNow = parseFloat(data.target);
                var prevStartTarget = parseFloat(heaterObj.startTarget());

                var heatingNow = self._isHeaterHeatingNow(eta, actualNow, targetNow);
                if (!heatingNow) {
                    // Reset when the heater returns to "Idle" (e.g. reached target).
                    heaterObj.startTemp(null);
                    heaterObj.startTarget(null);
                } else {
                    var needsReset =
                        !Number.isFinite(prevStartTarget) ||
                        Math.abs(prevStartTarget - targetNow) > 1e-6 ||
                        heaterObj.startTemp() === null ||
                        heaterObj.startTemp() === undefined;

                    if (needsReset) {
                        heaterObj.startTemp(actualNow);
                        heaterObj.startTarget(targetNow);
                    }
                }

                // Sound alert transitions.
                try {
                    var prevHeating = self._isHeaterHeatingNow(
                        prevEta,
                        prevActual,
                        prevTarget
                    );

                    // Reset target-reached marker if the target changes significantly.
                    if (
                        Number.isFinite(prevTarget) &&
                        Number.isFinite(targetNow) &&
                        Math.abs(prevTarget - targetNow) > 0.2
                    ) {
                        heaterObj._targetReachedNotifiedFor = null;
                        heaterObj._targetReachedNotifiedForNotification = null;
                    }

                    if (
                        self._isSoundEnabled() &&
                        self._isSoundEventEnabled("target_reached") &&
                        prevHeating &&
                        !heatingNow &&
                        Number.isFinite(targetNow) &&
                        targetNow > 0
                    ) {
                        var notifiedFor = heaterObj._targetReachedNotifiedFor;
                        if (
                            !Number.isFinite(notifiedFor) ||
                            notifiedFor === null ||
                            Math.abs(notifiedFor - targetNow) > 0.1
                        ) {
                            heaterObj._targetReachedNotifiedFor = targetNow;
                            // Noted all the same, so it is not announced later.
                            if (!etaHidden) {
                                self._playSoundEvent(heater, "target_reached");
                            }
                        }
                    }

                    if (
                        self._isNotificationEnabled() &&
                        self._isNotificationEventEnabled("target_reached") &&
                        prevHeating &&
                        !heatingNow &&
                        Number.isFinite(targetNow) &&
                        targetNow > 0
                    ) {
                        var notifiedForN =
                            heaterObj._targetReachedNotifiedForNotification;
                        if (
                            !Number.isFinite(notifiedForN) ||
                            notifiedForN === null ||
                            Math.abs(notifiedForN - targetNow) > 0.1
                        ) {
                            heaterObj._targetReachedNotifiedForNotification = targetNow;
                            if (!etaHidden) {
                                self._notifyEvent(heater, "target_reached", targetNow);
                            }
                        }
                    }

                    // The ETA also goes away while a heater that is off holds its
                    // temperature, so only the goal itself ends a cool-down.
                    if (targetNow > 0) {
                        heaterObj._cooldownPending = false;
                    } else if (etaKind === "cooling") {
                        heaterObj._cooldownPending = true;
                    }
                    var cooldownFinished =
                        heaterObj._cooldownPending &&
                        self._isCooldownGoalReached(
                            actualNow,
                            normalizedCooldown,
                            data.cooldown_mode
                        );
                    if (cooldownFinished) {
                        heaterObj._cooldownPending = false;
                    }

                    if (
                        self._isSoundEnabled() &&
                        self._isSoundEventEnabled("cooldown_finished") &&
                        cooldownFinished &&
                        !etaHidden
                    ) {
                        self._playSoundEvent(heater, "cooldown_finished");
                    }

                    if (
                        self._isNotificationEnabled() &&
                        self._isNotificationEventEnabled("cooldown_finished") &&
                        cooldownFinished &&
                        !etaHidden
                    ) {
                        self._notifyEvent(
                            heater,
                            "cooldown_finished",
                            normalizedCooldown
                        );
                    }
                } catch (_e) {
                    // ignore
                }

                // Record and render history graph (tab view).
                var tsSec = Date.now() / 1000.0;
                self._recordHeaterHistory(heaterObj, tsSec, actualNow, targetNow);
                self._renderHistoricalGraph(heaterObj);

                // Ensure sidebar becomes visible even if it was injected late.
                self._throttledEnsureSidebarBound();
            }
        };

        /**
         * Target shown for a heater: the heating target, or the cool-down target while cooling.
         *
         * @param {Object} heater - Heater model.
         * @returns {number} Target in °C, or NaN.
         */
        self._effectiveDisplayTargetC = (heater) => {
            if (!heater) {
                return NaN;
            }

            try {
                var kind = heater.etaKind ? heater.etaKind() : null;
                if (kind === "cooling") {
                    var ct = heater.cooldownTarget
                        ? parseFloat(heater.cooldownTarget())
                        : NaN;
                    if (Number.isFinite(ct) && ct > -100) {
                        return ct;
                    }
                }
            } catch (_e) {
                // ignore
            }

            return heater.target ? parseFloat(heater.target()) : NaN;
        };

        /**
         * Format "actual / target" for a heater.
         *
         * @param {Object} heater - Heater model.
         * @returns {string} Display text.
         */
        self.formatTempPair = (heater) => {
            if (!heater) {
                return "";
            }
            var actual = heater.actual ? parseFloat(heater.actual()) : NaN;
            var effTarget = self._effectiveDisplayTargetC(heater);

            if (!Number.isFinite(actual)) {
                return "";
            }

            if (!Number.isFinite(effTarget) || effTarget <= 0) {
                // When no target is set and we don't have a cooldown target, show only the actual.
                return self.formatTempDisplay(actual);
            }

            return `${self.formatTempDisplay(actual)}/${self.formatTempDisplay(effTarget)}`;
        };

        /**
         * Determine whether an ETA value should be considered visible.
         * @function TempETAViewModel#isETAVisible
         * @param {number|null|undefined} eta - ETA in seconds (may be null/undefined)
         * @returns {boolean} true if ETA should be shown to the user
         */
        self.isETAVisible = (eta) => eta !== null && eta !== undefined && eta >= 1;

        /**
         * Let the countdowns run on between two updates from the server.
         *
         * Some printers only report a temperature that changed, so a chamber may go
         * without an update for half a minute. When none came for the time one degree
         * should take, and at least 5 s, the countdown waits for the next one. It never
         * ends by itself.
         */
        self._tickCountdowns = () => {
            self.heaters().forEach((heater) => {
                var update = heater._etaUpdate;
                if (!self.isETAVisible(update.eta)) {
                    return;
                }
                var degrees = Math.abs(
                    self._effectiveDisplayTargetC(heater) - parseFloat(heater.actual())
                );
                var longest = Math.max(5, update.eta / Math.max(1, degrees));
                var passed = Math.min(longest, (Date.now() - update.at) / 1000);
                heater.eta(Math.max(1, update.eta - passed));
            });
        };

        /**
         * CSS class of a countdown: colour band by remaining time, or the state colour.
         *
         * @param {Object} heater - Heater model.
         * @returns {string} Class name.
         */
        self.getETAClass = (heater) => {
            if (!heater?.eta) return "hidden";

            var eta = heater.eta();
            if (!self.isETAVisible(eta)) {
                return "hidden";
            }

            if (heater.etaKind && heater.etaKind() === "cooling") {
                return "eta-cooling";
            }

            if (self._getColorMode() === "status") {
                return "eta-heating";
            }
            if (eta < 60) {
                return "eta-warning";
            } else if (eta < 300) {
                return "eta-info";
            }
            return "eta-normal";
        };

        /**
         * Progress helpers (percent to target).
         *
         * We intentionally compute this client-side from actual/target to keep the
         * backend payload small and robust across profiles/heaters.
         */
        self.isProgressVisible = (heater) => {
            if (!self.isProgressBarsEnabled()) {
                return false;
            }

            if (!heater?.actual || !heater.target) {
                return false;
            }

            var actual = parseFloat(heater.actual());
            var target = parseFloat(heater.target());

            if (!Number.isFinite(actual) || !Number.isFinite(target) || target <= 0) {
                return false;
            }

            return true;
        };

        /**
         * @param {Object} heater - Heater model.
         * @returns {boolean} True when the tab shows a progress bar for this heater.
         */
        self.isTabProgressVisible = (heater) => {
            if (!self.isProgressVisible(heater)) {
                return false;
            }

            // Tab view should reset/hide progress when the heater is back to "Idle".
            var eta = heater?.eta ? heater.eta() : null;
            var actual = heater?.actual ? parseFloat(heater.actual()) : NaN;
            var target = heater?.target ? parseFloat(heater.target()) : NaN;
            return self._isHeaterHeatingNow(eta, actual, target);
        };

        /**
         * Progress from the start temperature to the target.
         *
         * @param {Object} heater - Heater model.
         * @returns {number} Percent from 0 to 100.
         */
        self.getProgressPercent = (heater) => {
            if (!self.isProgressVisible(heater)) {
                return 0;
            }

            var actual = parseFloat(heater.actual());
            var target = parseFloat(heater.target());

            // Preferred: progress from startTemp -> target.
            var start = null;
            if (heater.startTemp && heater.startTarget) {
                var st = parseFloat(heater.startTemp());
                var tt = parseFloat(heater.startTarget());
                if (Number.isFinite(st) && Number.isFinite(tt) && tt > 0) {
                    start = st;
                    target = tt;
                }
            }

            if (!Number.isFinite(actual) || !Number.isFinite(target) || target <= 0) {
                return 0;
            }

            // If start is unknown, fall back to actual/target.
            var pct = 0;
            if (start === null || start === undefined || !Number.isFinite(start)) {
                pct = (actual / target) * 100.0;
            } else {
                var denom = target - start;
                if (!Number.isFinite(denom) || denom <= 0.001) {
                    pct = (actual / target) * 100.0;
                } else {
                    pct = ((actual - start) / denom) * 100.0;
                }
            }

            if (!Number.isFinite(pct)) {
                pct = 0;
            }
            pct = Math.max(0, Math.min(100, pct));
            return pct;
        };

        /**
         * @param {Object} heater - Heater model.
         * @returns {string} CSS class of the progress bar.
         */
        self.getProgressBarClass = (heater) => {
            if (self._getColorMode() === "status") {
                if (heater?.etaKind && heater.etaKind() === "cooling") {
                    return "eta-cooling";
                }
                var eta = heater?.eta ? heater.eta() : null;
                var actual = heater?.actual ? parseFloat(heater.actual()) : NaN;
                var target = heater?.target ? parseFloat(heater.target()) : NaN;
                return self._isHeaterHeatingNow(eta, actual, target)
                    ? "eta-heating"
                    : "eta-idle";
            }

            // Reuse the ETA coloring bands. When ETA is hidden, use a neutral style.
            var c = self.getETAClass(heater);
            if (!c || c === "hidden") {
                return "eta-normal";
            }
            return c;
        };

        /**
         * Return a user-facing label for a heater id.
         * @function TempETAViewModel#getHeaterLabel
         * @param {string} heaterName - heater identifier (e.g. 'tool0','bed')
         * @returns {string} localized label
         */
        self.getHeaterLabel = (heaterName) => {
            var labels = {
                bed: _gettext("Bed"),
                chamber: _gettext("Chamber")
            };
            if (labels[heaterName]) {
                return labels[heaterName];
            }
            return heaterName.charAt(0).toUpperCase() + heaterName.slice(1);
        };

        /**
         * Return the localized idle text for a heater (e.g. 'Idle' or 'Cooling').
         * @function TempETAViewModel#getHeaterIdleText
         * @param {Heater} heater - heater object
         * @returns {string} localized idle text
         */
        self.getHeaterIdleText = (heater) => {
            if (heater?.etaKind && heater.etaKind() === "cooling") {
                return _gettext("Cooling");
            }
            return _gettext("Idle");
        };

        /**
         * @param {Object} heater - Heater model.
         * @returns {string} CSS class for a heater without countdown.
         */
        self.getHeaterIdleClass = (heater) => {
            if (heater?.etaKind && heater.etaKind() === "cooling") {
                return "eta-cooling";
            }
            return "eta-idle";
        };

        /**
         * Sort heaters: tools first in number order, then bed, then chamber.
         *
         * @param {Object[]} heaters - Heater models.
         * @returns {Object[]} Sorted copy.
         */
        self.sortHeaters = (heaters) =>
            heaters.slice().sort((a, b) => {
                var nameA = a.name;
                var nameB = b.name;

                var orderA = 999;
                var orderB = 999;

                if (nameA.indexOf("tool") === 0) {
                    orderA = parseInt(nameA.replace("tool", ""), 10);
                } else if (nameA === "bed") {
                    orderA = 1000;
                } else if (nameA === "chamber") {
                    orderA = 1001;
                }

                if (nameB.indexOf("tool") === 0) {
                    orderB = parseInt(nameB.replace("tool", ""), 10);
                } else if (nameB === "bed") {
                    orderB = 1000;
                } else if (nameB === "chamber") {
                    orderB = 1001;
                }

                return orderA - orderB;
            });

        /**
         * @param {string} heaterName - Heater id.
         * @returns {string} Font Awesome icon class.
         */
        self.getHeaterIcon = (heaterName) => {
            if (heaterName === "bed") {
                return "fa-bed";
            } else if (heaterName === "chamber") {
                return "fa-cube";
            } else {
                return "fa-fire";
            }
        };

        self.displayHeaters = ko.computed(() => {
            var heaters = self
                .heaters()
                .filter(
                    (h) =>
                        h.actual() !== null ||
                        h.target() !== null ||
                        self.isETAVisible(h.eta())
                );
            // Sort in logical order: tools, bed, chamber
            return self.sortHeaters(heaters);
        });

        // Visible heaters (ETA >= 1s)
        self.visibleHeaters = ko.computed(() =>
            self.displayHeaters().filter((h) => self.isETAVisible(h.eta()))
        );

        self.showETA = ko.pureComputed(
            () => self.isComponentEnabled("navbar") && self.visibleHeaters().length > 0
        );

        // Yes or no only notifies on a change, the heater lists on every temperature.
        self.showSidebar = ko.pureComputed(
            () => self.isComponentEnabled("sidebar") && self.displayHeaters().length > 0
        );

        /** Show or hide navbar, sidebar and tab according to the settings and the heaters known. */
        self._applyComponentVisibility = () => {
            $("#sidebar_plugin_temp_eta_wrapper").toggle(self.showSidebar());

            var showTab = self.isComponentEnabled("tab");
            $("#tab_plugin_temp_eta_link").toggle(!!showTab);

            // Backwards compatible fallback (in case markup differs)
            var $tabAnchor = $("a[href='#tab_plugin_temp_eta']");
            if ($tabAnchor.length) {
                $tabAnchor.closest("li").toggle(!!showTab);
                $tabAnchor.toggle(!!showTab);
            }
        };

        /** Re-apply the placement visibility whenever a related setting changes. */
        self._setupVisibilitySubscriptions = () => {
            var ps = self._pluginSettings();
            if (!ps) {
                self._applyComponentVisibility();
                return;
            }

            ["enabled", "show_in_sidebar", "show_in_navbar", "show_in_tab"].forEach(
                (key) => {
                    try {
                        var obs = ps[key];
                        if (obs && typeof obs.subscribe === "function") {
                            obs.subscribe(self._applyComponentVisibility);
                        }
                    } catch (_e) {
                        // Best effort; nothing to recover here.
                    }
                }
            );

            self.showSidebar.subscribe(self._applyComponentVisibility);
            self._applyComponentVisibility();
        };

        self.heaterColumns = ko.computed(() => {
            var visible = self.visibleHeaters();
            var columns = [];
            for (var i = 0; i < visible.length; i += 2) {
                columns.push(visible.slice(i, Math.min(i + 2, visible.length)));
            }
            return columns;
        });

        /** OctoPrint callback; nothing to do before binding. */
        self.onBeforeBinding = () => {};

        /**
         * Force a re-render of every heater chart, bypassing the per-heater
         * throttle. Used when the history sub-tab becomes visible so Flot can
         * measure the now-laid-out container even without a temperature update.
         */
        self._forceRenderAllGraphs = () => {
            var keys = [];
            try {
                keys = Object.keys(self.heaterData || {});
            } catch (_e) {
                keys = [];
            }
            for (var i = 0; i < keys.length; i++) {
                var h = self.heaterData[keys[i]];
                if (h) {
                    h._lastGraphRenderMs = 0;
                    self._renderHistoricalGraph(h);
                }
            }
        };

        /**
         * Debounced wrapper around _forceRenderAllGraphs for high-frequency
         * triggers (window resize). Resize fires many events per second and
         * _forceRenderAllGraphs bypasses the per-heater render throttle, so
         * without debouncing each event would force a full, expensive Flot
         * re-render and cause UI jank. Coalesce bursts into a single redraw.
         */
        self._debouncedForceRenderAllGraphs = () => {
            if (self._forceRenderDebounceTimer) {
                window.clearTimeout(self._forceRenderDebounceTimer);
            }
            self._forceRenderDebounceTimer = window.setTimeout(() => {
                self._forceRenderDebounceTimer = null;
                self._forceRenderAllGraphs();
            }, 150);
        };

        /**
         * OctoPrint callback: set up visibility, subscriptions, the countdown and graph
         * re-rendering.
         */
        self.onAfterBinding = () => {
            self._setupVisibilitySubscriptions();
            self._setupExtendedSettingsSubscriptions();
            self._ensureSidebarBound();
            window.setInterval(self._tickCountdowns, 1000);

            // Re-render the charts when the history sub-tab is shown: Flot needs
            // the container laid out (non-zero size) before it can draw. Events
            // are namespaced (.tempEtaGraphs) so they can be unbound cleanly.
            try {
                $(document).on(
                    "shown.bs.tab.tempEtaGraphs",
                    '#temp_eta_subtabs a[href="#temp_eta_subtab_history"]',
                    () => {
                        self._forceRenderAllGraphs();
                    }
                );
                $(window).on("resize.tempEtaGraphs", () => {
                    self._debouncedForceRenderAllGraphs();
                });
            } catch (_e) {
                // ignore
            }
        };

        /** OctoPrint callback: bind and check the settings page, refresh the MQTT tab. */
        self.onSettingsShown = () => {
            self._bindSettingsWithRetry();
            // Closing the dialog may have put the saved values back.
            self._checkNumberInputs();
            self.mqtt.refresh();
        };
    }

    OCTOPRINT_VIEWMODELS.push({
        construct: TempETAViewModel,
        dependencies: [
            "settingsViewModel",
            "printerStateViewModel",
            "printerProfilesViewModel",
            "loginStateViewModel"
        ],
        elements: [
            "#tab_plugin_temp_eta",
            "#navbar_plugin_temp_eta",
            "#sidebar_plugin_temp_eta"
        ]
    });
});
