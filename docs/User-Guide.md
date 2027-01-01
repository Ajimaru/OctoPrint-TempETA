<!-- markdownlint-disable MD033 -->

# User Guide

Temperature ETA shows how long it will take until the bed, the hotend or the chamber reaches
its target, and after printing, how long until it has cooled down. Settings are described on
the [Configuration](Configuration.md) page.

The interface follows OctoPrint's language setting; English and German are included.

## Where the countdowns appear

<img src="../assets/img/sidebar.png" width="300" alt="Sidebar with countdowns and progress bars for tool and bed">

- **Sidebar:** one row per heater with countdown, current and target temperature and a
  progress bar.
- **Navbar:** a compact countdown of the heaters that are currently heating or cooling.
- **Tab:** large countdowns per heater (**Real-time Countdown**) and a temperature graph per
  heater (**Historical graph**).

Each placement can be switched off. Heaters are added as OctoPrint reports them: every tool
(`tool0`, `tool1`, …), the bed and the chamber.

## Heating

<img src="../assets/img/heating.png" width="560" alt="Tab with a heating countdown for the hotend">

When a heater has a target and is at least the **heating threshold** below it, the countdown
starts. It disappears when the target is reached (optionally with a sound or a toast). The
countdown colour reflects the remaining time or the state, depending on the colour mode.

The **Historical graph** tab shows the measured and the target temperature over time. Point
at a line to see the time and both temperatures at that moment.

<img src="../assets/img/history.png" width="560" alt="Historical graph with measured and target temperature and the values at one point">

## Cooling down

<img src="../assets/img/cooling.png" width="560" alt="Tab with a cool-down countdown">

When a heater's target is set to 0 after it was hot, a cool-down countdown starts:

- **Threshold mode** (default): until the heater reaches its cool-down target, e.g. a bed
  that is safe to touch at 40 °C. The countdown takes into account that a heater cools down
  slower the closer it gets to room temperature. It appears once the heater has lost 2 °C,
  for a bed after about half a minute.
- **Ambient mode:** until the heater is close to room temperature, either a value you enter
  or the lowest temperature the plugin has seen.

## How it works

```mermaid
flowchart LR
    printer["Printer"] -- "temperature reports (~2 Hz)" --> op["OctoPrint"]
    op -- "PrinterCallback" --> plugin["Temperature ETA<br/>history per heater"]
    plugin -- "fit: exponential or linear" --> eta["ETA per heater"]
    eta -- "eta_update (1 Hz)" --> ui["Navbar · sidebar · tab"]
    eta -. "optional" .-> mqtt["OctoPrint-MQTT<br/>→ broker / Home Assistant"]
    plugin -- "per printer profile" --> disk[("history_&lt;profile&gt;.json")]
```

1. OctoPrint passes every temperature report (about twice a second) to the plugin.
2. The plugin keeps a history of the heat-up per heater and fits it with the selected algorithm:
   **exponential** (default, models the slow-down near the target) or **linear**.
3. Once per update interval the ETAs go to the browser, which counts down on its own in
   between; an ETA of `None` clears a countdown.
4. Optionally the same data is published over [MQTT](MQTT.md).
5. The history is saved per printer profile, so a restart during a long heat-up keeps the
   fit data.

The calculations are plain Python on data OctoPrint already receives; the impact on a print
is negligible. Details on the math are on the [Algorithms](Algorithms.md) page.

## FAQ

### Why does the ETA get longer at first?

At the start of a heat-up nothing shows yet how much the heater will slow down near its
target. The first values are therefore too short, most of all for a chamber. They get longer
once the slow-down shows and settle from about half-way on. The countdown moves gradually,
so a sudden change of the heating rate shows with some delay.

### Does it work with several hotends and a chamber?

Yes. Heaters are registered as OctoPrint reports them, including `tool1`, `tool2` and the
chamber.

### Can I hide the ETA during a print?

Yes, enable **Hide ETA while printing**. With it off (default), an ETA is shown whenever the
target is set at least the heating threshold above the current temperature.

During a print the tab and the sidebar then show a note instead of the countdowns, the
navbar shows nothing, and there are no sounds or messages. The **Historical graph** keeps
running, and MQTT still gets the temperatures, only without an ETA.

<img src="../assets/img/hidden_tab.png" width="560" alt="Tab during a print with the note that the countdown is hidden">

<img src="../assets/img/hidden_sidebar.png" width="300" alt="Sidebar during a print with the note that the countdown is hidden">

### The countdown never shows up

Check that the plugin and the heating ETA are enabled, that the heater is far enough below
its target (heating threshold) and that the placement you look at is switched on. The first
ETA also takes a rise of 2 °C, for a chamber that is up to a minute or so. **Debug logging**
writes throttled diagnostics to `octoprint.log`.
