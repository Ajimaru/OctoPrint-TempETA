// Tests for the view model's settings; run with `node --test tests/js/*.test.js`.
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const STATIC = path.join(__dirname, "../../octoprint_temp_eta/static/js");

/** The few parts of Knockout the constructor needs, without change tracking. */
const observable = (value) => {
    const read = (...args) => (args.length ? (value = args[0]) : value);
    read.subscribe = () => {};
    return read;
};
const computed = (options) => {
    const read = (...args) =>
        args.length ? options.write(args[0]) : (options.read || options)();
    read.subscribe = () => {};
    return read;
};
const ko = {
    observable,
    observableArray: (items = []) =>
        Object.assign(observable(items), {push: (item) => items.push(item)}),
    computed,
    pureComputed: computed,
    unwrap: (value) => (typeof value === "function" ? value() : value)
};

/**
 * Build the view model as OctoPrint does; `log` collects its console output.
 * `browser` replaces parts of the page.
 */
const build = (settings, browser = {}) => {
    const log = [];
    const jQuery = browser.jQuery || (() => ({on() {}, length: 0}));
    const context = vm.createContext({
        $: (arg) => (typeof arg === "function" ? arg() : jQuery(arg)),
        ko: {...ko, applyBindings: browser.applyBindings, cleanNode() {}},
        gettext: (text) => text,
        console: {debug: (...args) => log.push(args)},
        document: browser.document || {},
        PNotify: browser.PNotify,
        setTimeout() {},
        setInterval: browser.setInterval || (() => {}),
        OCTOPRINT_VIEWMODELS: []
    });
    if (browser.now) {
        context.Date = {now: browser.now};
    }
    context.window = context;
    for (const name of ["temp_eta-mqtt.js", "temp_eta.js"]) {
        const file = path.join(STATIC, name);
        vm.runInContext(fs.readFileSync(file, "utf8"), context, {filename: file});
    }
    const root = {plugins: {temp_eta: settings}};
    const Model = context.OCTOPRINT_VIEWMODELS[0].construct;
    const settingsViewModel = {settings: root, selectTab: browser.selectTab};
    return {log, settings, model: new Model([settingsViewModel, {}, {}, {}])};
};

/** A number field of the settings page, with what jQuery offers for it as `$`. */
const numberField = (id, value, min, max) => {
    const field = {id, value, min, max, focused: false};
    field.closest = () => ({id: `${id}_tab`});
    field.focus = () => (field.focused = true);
    field.marked = () => field["aria-invalid"] === "true";
    const $ = {
        is: () => true,
        val: () => field.value,
        attr: (name, to) => (to === undefined ? field[name] : (field[name] = to)),
        removeAttr: (name) => delete field[name],
        remove() {}
    };
    for (const name of ["closest", "find", "addClass", "removeClass"]) {
        $[name] = () => $;
    }
    return Object.assign(field, {$});
};

/**
 * Build the view model with a settings page that holds number `fields`. `bound`
 * collects the bound elements, `opened` the pages and tabs it opens and `notices` its
 * messages. `send` fires an event that bubbles up to the settings dialog, `press`
 * clicks a button of the dialog and tells whether the button gets the click.
 */
const buildWithPage = (settings, fields = []) => {
    const clicks = [];
    const dialog = {addEventListener: (_event, handler) => clicks.push(handler)};
    const page = {closest: () => dialog};
    const data = new Map();
    const listeners = [];
    const bound = [];
    const opened = [];
    const notices = [];
    const missing = {
        length: 0,
        on() {},
        toggle() {},
        data() {},
        attr() {},
        appendTo() {}
    };
    missing.text = () => missing;
    const found = {
        length: 1,
        get: () => page,
        data: (key, value) =>
            value === undefined ? data.get(key) : data.set(key, value),
        removeData: (key) => data.delete(key),
        find: () => ({get: () => fields}),
        on() {}
    };
    const jQuery = (arg) => {
        if (arg === "#settings_plugin_temp_eta" || arg === page) {
            return found;
        }
        if (arg === "#temp_eta_settings_tabs") {
            return {find: (link) => ({tab: () => opened.push(link)})};
        }
        if (fields.includes(arg)) {
            return arg.$;
        }
        if (arg && arg.isDocument) {
            return {
                on: (event, _selector, handler) => listeners.push({event, handler})
            };
        }
        return missing;
    };
    const built = build(settings, {
        jQuery,
        document: {isDocument: true},
        applyBindings: (_model, element) => bound.push(element),
        selectTab: (name) => opened.push(name),
        PNotify: function (notice) {
            notices.push(notice);
        }
    });
    const send = (event) =>
        listeners
            .filter((item) => item.event === event)
            .forEach((item) => item.handler());
    const press = (button) => {
        let reached = true;
        const target = {closest: (selector) => (selector.includes(button) ? {} : null)};
        const stopPropagation = () => (reached = false);
        clicks.forEach((handler) => handler({target, stopPropagation}));
        return reached;
    };
    return {...built, page, bound, opened, notices, send, press};
};

test("reading the settings looks them up once", () => {
    const {model, settings} = build({debug_logging: observable(false)});
    const resolve = model._resolveSettingsRoot;
    let lookups = 0;
    model._resolveSettingsRoot = () => {
        lookups++;
        return resolve();
    };
    assert.equal(model._pluginSettings(), settings);
    assert.equal(lookups, 1);
});

test("debug logging follows its setting", () => {
    const {model, settings, log} = build({debug_logging: observable(false)});
    model._pluginSettings();
    assert.equal(log.length, 0);
    settings.debug_logging(true);
    model._pluginSettings();
    assert.equal(log.length, 1);
});

test("the settings page is bound once, however often the dialog opens", () => {
    const {model, page, bound} = buildWithPage({enabled: observable(true)});
    model.onAfterBinding();
    for (let i = 0; i < 3; i++) {
        model.onSettingsShown();
        model.onSettingsHidden?.();
    }
    assert.deepEqual(bound, [page]);
});

test("tooltips in the settings dialog do not bind the page again", () => {
    const {model, page, bound, send} = buildWithPage({enabled: observable(true)});
    model.onAfterBinding();
    model.onSettingsShown();
    // A tooltip sends the same events as the dialog around it.
    for (let i = 0; i < 3; i++) {
        send("shown");
        send("hidden");
    }
    assert.deepEqual(bound, [page]);
});

test("an invalid number stops the save and is shown", () => {
    const fields = [numberField("size", "60", 10, 300), numberField("window", "-5", 10)];
    const page = buildWithPage({enabled: observable(true)}, fields);
    page.model.onSettingsShown();
    assert.equal(page.press("settings-save"), false);
    assert.deepEqual(page.opened, ["settings_plugin_temp_eta", 'a[href="#window_tab"]']);
    assert.deepEqual(
        fields.map((field) => [field.marked(), field.focused]),
        [
            [false, false],
            [true, true]
        ]
    );
    assert.equal(page.notices.length, 1);
});

test("the settings are saved once the number is corrected", () => {
    const field = numberField("window", "", 10, 1800);
    const {model, press, notices} = buildWithPage({enabled: observable(true)}, [field]);
    model.onSettingsShown();
    assert.equal(press("settings-save"), false);
    field.value = "1800";
    assert.equal(press("settings-save"), true);
    assert.equal(field.marked(), false);
    assert.equal(notices.length, 1);
});

test("an optional number may be empty, but not wrong", () => {
    const field = numberField("ambient", "", 0, 80);
    field["data-allow-empty"] = "true";
    const {model, press} = buildWithPage({enabled: observable(true)}, [field]);
    model.onSettingsShown();
    assert.equal(press("settings-save"), true);
    field.validity = {badInput: true};
    assert.equal(press("settings-save"), false);
});

test("an invalid number does not keep the settings dialog open", () => {
    const field = numberField("window", "1801", 10, 1800);
    const {model, press, notices} = buildWithPage({enabled: observable(true)}, [field]);
    model.onSettingsShown();
    assert.equal(press("settings-close-button"), true);
    assert.equal(notices.length, 0);
});

test("opening the settings checks the numbers again", () => {
    const field = numberField("window", "-5", 10, 1800);
    const {model} = buildWithPage({enabled: observable(true)}, [field]);
    model.onSettingsShown();
    assert.equal(field.marked(), true);
    // Closing without saving puts the saved value back.
    field.value = "120";
    model.onSettingsShown();
    assert.equal(field.marked(), false);
});

test("a wrong heating threshold is kept for the check", () => {
    for (const [unit, entries] of [
        ["c", {"7.5": "7.5", "-3": "-3.0", "999": "999.0", "": ""}],
        ["f", {"9": "9.0", "-3": "-3.0", "999": "999.0", "": ""}]
    ]) {
        const {model} = build({
            threshold_unit: observable(unit),
            threshold_start: observable(5)
        });
        for (const [entry, shown] of Object.entries(entries)) {
            model.thresholdStartDisplay(entry);
            assert.equal(model.thresholdStartDisplay(), shown);
        }
    }
});

/**
 * Build the view model with a clock. `update` sends what the server knows about the
 * chamber, `wait` lets seconds pass, and `shown` is the countdown on the page.
 */
const buildWithClock = () => {
    let now = 0;
    const timers = [];
    const nothing = {on() {}, toggle() {}, length: 0};
    const {model} = build(
        {
            enabled: observable(true),
            show_historical_graph: observable(true),
            sound_enabled: observable(true),
            sound_target_reached: observable(true),
            sound_cooldown_finished: observable(true),
            notification_enabled: observable(true),
            notification_target_reached: observable(true),
            notification_cooldown_finished: observable(true)
        },
        {
            jQuery: () => nothing,
            now: () => now,
            setInterval: (handler, ms) => timers.push({handler, ms, due: ms})
        }
    );
    model.onAfterBinding();
    const update = (eta, actual, more = {}) =>
        model.onDataUpdaterPluginMessage("temp_eta", {
            type: "eta_update",
            heater: "chamber",
            eta,
            eta_kind: "heating",
            actual,
            target: 55,
            ...more
        });
    const wait = (seconds) => {
        for (const end = now + seconds * 1000; now < end;) {
            now += 100;
            for (const timer of timers.filter((item) => item.due <= now)) {
                timer.due += timer.ms;
                timer.handler();
            }
        }
    };
    const shown = () => model.formatETA(model.heaterData.chamber.eta());
    return {model, update, wait, shown};
};

test("the countdown runs on between two updates", () => {
    const {update, wait, shown} = buildWithClock();
    update(600, 45);
    assert.equal(shown(), "10:00");
    wait(1);
    assert.equal(shown(), "9:59");
    wait(29);
    assert.equal(shown(), "9:30");
    update(580, 46);
    assert.equal(shown(), "9:40");
    wait(1);
    assert.equal(shown(), "9:39");
});

test("the countdown waits when no degree arrives", () => {
    const {update, wait, shown} = buildWithClock();
    update(600, 45);
    wait(300);
    // 600 s for 10 C are 60 s for the next one.
    assert.equal(shown(), "9:00");
});

test("a fast heater counts down between updates, too", () => {
    const {update, wait, shown} = buildWithClock();
    update(40, 55, {target: 255});
    wait(3);
    assert.equal(shown(), "0:37");
});

test("the countdown uses the cool-down goal while cooling", () => {
    const {update, wait, shown} = buildWithClock();
    update(600, 60, {target: 0, eta_kind: "cooling", cooldown_target: 50});
    wait(300);
    assert.equal(shown(), "9:00");
});

test("only the server ends a countdown", () => {
    const {model, update, wait, shown} = buildWithClock();
    update(3, 49);
    wait(10);
    assert.equal(shown(), "0:01");
    assert.equal(model.isETAVisible(model.heaterData.chamber.eta()), true);
    update(null, 54, {eta_kind: null});
    wait(10);
    assert.equal(shown(), "--:--");
});

test("a hidden countdown leaves the temperatures to the graph", () => {
    const {model, update, wait} = buildWithClock();
    const hidden = {eta_kind: null, eta_hidden: true};
    assert.equal(model.etaHidden(), false);
    update(600, 45);
    for (const actual of [46, 47, 48]) {
        wait(1);
        update(null, actual, hidden);
    }
    assert.equal(model.etaHidden(), true);
    const samples = model.heaterData.chamber._history.map((sample) => sample.a);
    assert.deepEqual([...samples], [45, 46, 47, 48]);
    assert.equal(model.displayHeaters().length, 1);
    assert.equal(model.visibleHeaters().length, 0);

    update(400, 49);
    assert.equal(model.etaHidden(), false);
    assert.equal(model.visibleHeaters().length, 1);
});

test("a hidden countdown makes no sound and shows no message", () => {
    for (const hidden of [false, true]) {
        const {model, update} = buildWithClock();
        const alerts = [];
        model._playSoundEvent = (_heater, event) => alerts.push(`sound ${event}`);
        model._notifyEvent = (_heater, event) => alerts.push(`message ${event}`);
        const more = {eta_hidden: hidden};
        const off = {...more, target: 0, cooldown_target: 50};
        update(null, 45, {...more, eta_kind: null});
        update(null, 55, {...more, eta_kind: null});
        // Off and cooling since before the print.
        update(60, 54, {...off, eta_kind: "cooling", eta_hidden: false});
        update(null, 50, {...off, eta_kind: null});
        const expected = hidden
            ? []
            : [
                  "sound target_reached",
                  "message target_reached",
                  "sound cooldown_finished",
                  "message cooldown_finished"
              ];
        assert.deepEqual(alerts, expected);
    }
});

test("a target reached during the print is not announced after it", () => {
    const {model, update} = buildWithClock();
    const alerts = [];
    model._playSoundEvent = (_heater, event) => alerts.push(event);
    model._notifyEvent = (_heater, event) => alerts.push(event);
    update(null, 45, {eta_kind: null, eta_hidden: true});
    update(null, 55, {eta_kind: null, eta_hidden: true});
    update(null, 54, {eta_kind: null});
    update(null, 55, {eta_kind: null});
    assert.deepEqual(alerts, []);
});

/** A heater with graph samples of one second each: [measured, target] in °C. */
const heater = (...samples) => ({
    name: "bed",
    _history: samples.map(([a, tg], i) => ({t: 1796400000 + i, a, tg}))
});

/** Local time as the axis of the graph shows it. */
const clockTime = (seconds) => new Date(seconds * 1000).toTimeString().slice(0, 8);

test("a point of the graph names its time, measured and target temperature", () => {
    const {model} = build({threshold_unit: observable("c")});
    const bed = heater([54.26, 60], [55, 60]);

    assert.deepEqual(
        [...model._graphPointLines(bed, 1796400001000)],
        [
            clockTime(1796400001),
            "Measured temperature: 55.0°C",
            "Target temperature: 60.0°C"
        ]
    );
    assert.equal(
        model._graphPointLines(bed, 1796400000000)[1],
        "Measured temperature: 54.3°C"
    );
});

test("a point of a heater that is off has no target temperature", () => {
    const {model} = build({threshold_unit: observable("c")});

    assert.deepEqual(
        [...model._graphPointLines(heater([54, 0]), 1796400000000)],
        [clockTime(1796400000), "Measured temperature: 54.0°C"]
    );
});

test("a point of the graph uses the unit of its axis", () => {
    const {model} = build({threshold_unit: observable("f")});

    assert.deepEqual(
        [...model._graphPointLines(heater([50, 100]), 1796400000000)].slice(1),
        ["Measured temperature: 122.0°F", "Target temperature: 212.0°F"]
    );
});

test("a point that is no longer kept has nothing to say", () => {
    const {model} = build({threshold_unit: observable("c")});

    assert.deepEqual([...model._graphPointLines(heater([50, 60]), 1)], []);
});
