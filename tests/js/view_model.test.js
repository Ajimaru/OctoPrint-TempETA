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
    const read = () => (options.read || options)();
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
    return {log, settings, model: new Model([{settings: root}, {}, {}, {}])};
};

/**
 * Build the view model with a settings page. `bound` collects the bound elements,
 * `send` fires an event that bubbles up to the settings dialog.
 */
const buildWithPage = (settings) => {
    const page = {};
    const data = new Map();
    const listeners = [];
    const bound = [];
    const missing = {length: 0, on() {}, toggle() {}, data() {}, attr() {}};
    const found = {
        length: 1,
        get: () => page,
        data: (key, value) =>
            value === undefined ? data.get(key) : data.set(key, value),
        removeData: (key) => data.delete(key),
        on() {}
    };
    const jQuery = (arg) => {
        if (arg === "#settings_plugin_temp_eta" || arg === page) {
            return found;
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
        applyBindings: (_model, element) => bound.push(element)
    });
    const send = (event) =>
        listeners
            .filter((item) => item.event === event)
            .forEach((item) => item.handler());
    return {...built, page, bound, send};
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
