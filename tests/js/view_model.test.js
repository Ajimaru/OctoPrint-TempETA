// Tests for the view model's settings lookup; run with `node --test tests/js/*.test.js`.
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

/** Build the view model as OctoPrint does; `log` collects its console output. */
const build = (settings) => {
    const log = [];
    const jQuery = (arg) => (typeof arg === "function" ? arg() : {on() {}, length: 0});
    const context = vm.createContext({
        $: jQuery,
        ko,
        gettext: (text) => text,
        console: {debug: (...args) => log.push(args)},
        document: {},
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
