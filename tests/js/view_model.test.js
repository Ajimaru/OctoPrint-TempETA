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
    observableArray: (items) => observable(items || []),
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
        OCTOPRINT_VIEWMODELS: []
    });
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
