# Smart Damper Thermostat for Home Assistant

[![GitHub release](https://img.shields.io/github/release/ssalahi/damper-thermostat.svg)](https://github.com/ssalahi/damper-thermostat/releases)

A Home Assistant custom integration for zoned HVAC systems that use motorized duct dampers. Each zone gets its own virtual thermostat. That thermostat follows your **main thermostat** and opens or closes the zone's **damper switches**, based on the zone's own temperature and what the main system is doing.

The integration never turns your furnace or AC on or off. Your main thermostat stays in charge of the equipment. The integration only decides which zones receive air.

## What is a damper thermostat?

Zoned systems use motorized dampers in the ductwork to send conditioned air only to the rooms that need it. This integration creates one climate entity per zone. Each one:

- averages one or more temperature sensors to get the zone temperature
- watches the main thermostat's mode (heat or cool) and its current action (heating, cooling, fan, idle)
- closes the zone's damper once the zone has reached its target, and keeps it open otherwise
- enforces a house-wide limit on how many dampers can be closed at once, so the blower always has enough open duct

## Features

- **Multiple sensors per zone**: temperature (required) and humidity (optional) are averaged across all selected sensors. Sensors that are unavailable or report non-numeric values are skipped.
- **Five modes**: Heat, Cool, Heat/Cool (two setpoints), Auto and Off.
- **Coordination with the main thermostat**: a zone closes its damper if its mode conflicts with the main system's mode, for example a Cool zone while the main thermostat is heating.
- **Fan behavior**: separate Heat Fan Mode and Cold Fan Mode settings (`Auto`, `Smart`, `Off`) decide what the damper does when the main system is only running the fan.
- **Reverse Heat/Cool Range**: a per-zone toggle that swaps which Heat/Cool setpoint is used for heating and which for cooling.
- **Damper limit with priorities**: a global priority list of every damper and a maximum number that may be closed at the same time.
- **State persistence**: setpoints, mode, the reverse toggle and the fan modes survive restarts.
- **UI setup only**: everything is configured from **Settings → Devices & Services**. There is no YAML configuration.

## Requirements

- Home Assistant **2026.11.0** or newer
- A main thermostat (`climate.*` entity) that reports its mode as `heat` or `cool` and its current action in the `hvac_action` attribute
- One `switch.*` entity per damper (on = open, off = closed)
- At least one temperature sensor per zone (`sensor.*` with device class `temperature`)
- Optional: humidity sensors (`sensor.*` with device class `humidity`)

Home Assistant can use °F or °C. The zone converts each sensor reading from the unit the sensor reports, and the main thermostat's target from the unit Home Assistant uses. The thermostat card, the setup forms and the tolerance sensors all show Home Assistant's unit. Settings are saved in °F internally, so switching Home Assistant between °F and °C keeps them.

<!-- ha-marketplace:exclude-start -->
## Installation

### Marketplace (recommended)

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=ssalahi&repository=damper-thermostat&category=integration)

Damper Thermostat isn't in the Marketplace catalog yet, so you add it from its link. Select the badge above, or do it by hand:

1. In Home Assistant, go to **Settings → Marketplace**.
2. Select **Add from link** and enter `ssalahi/damper-thermostat`. The Marketplace asks you to connect GitHub first if you haven't yet.
3. Open **Damper Thermostat** and install it.

You don't need to restart after the first install. Updates appear under **Settings → Updates**, and the Marketplace asks you to restart after one.

If you installed it with HACS before Home Assistant 2026.11, there's nothing to do. The Marketplace took it over and keeps updating it.

### Manual

1. Download or clone this repository.
2. Copy `custom_components/damper_thermostat` into your Home Assistant `config/custom_components/` folder. Or run the install script from the repository root:
   ```bash
   ./install.sh /path/to/homeassistant/config
   ```
3. Restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Configuration

Setup has two parts: one **Global Settings** entry shared by the whole house, then one entry per **zone**. Both are added the same way: **Settings → Devices & Services → + Add Integration → Damper Thermostat**.

### Step 1: Global Settings (first time only)

The first time you add the integration, it asks for the Global Settings. Every later **Add Integration** creates a zone.

| Field | Required | Description | Default | Allowed |
|-------|----------|-------------|---------|---------|
| Global Actuator Switches List (Priority Order) | Yes | Every damper switch in the house, in priority order. The first one listed has the highest priority. | – | switch entities |
| Global Maximum Switches Off Limit | No | The most dampers that may be closed at the same time | 3 | 1–10 |
| Global Minimum Temperature | No | The lowest setpoint the zone thermostats allow | 60°F | 40–80 |
| Global Maximum Temperature | No | The highest setpoint the zone thermostats allow | 80°F | 50–100 |

The minimum must be lower than the maximum.

### Step 2: Add a zone

| Field | Required | Description | Default | Allowed |
|-------|----------|-------------|---------|---------|
| Name | Yes | Zone name, which also becomes the device name | – | |
| Temperature Sensor(s) | Yes | One or more sensors. Their average is the zone temperature. | – | temperature sensors |
| Humidity Sensor (Optional) | No | One or more sensors. Their average is shown as the zone humidity; it is not used for control. | – | humidity sensors |
| Main Thermostat | Yes | The thermostat that runs your HVAC equipment | – | climate entity |
| Actuator Switch | Yes | The damper switch or switches for this zone. Each one must already be in the global list. | – | switch entities |
| Cold Tolerance | No | While cooling, how far below the target the zone must drop before its damper closes | 0.5°F | 0.1–10 |
| Hot Tolerance | No | While heating, how far above the target the zone must rise before its damper closes | 0.5°F | 0.1–10 |
| Initial Target Temperature | No | Starting setpoint for Heat and Cool modes | 74°F | 50–80 |
| Target Temperature Low | No | Starting low setpoint for Heat/Cool mode | 72°F | 40–80 |
| Target Temperature High | No | Starting high setpoint for Heat/Cool mode | 76°F | 50–99 |
| Initial HVAC Mode | No | The mode the zone starts in | Auto | heat, cool, auto, heat_cool, off |

The tables give °F values. In a Celsius system the forms show the same values in °C: for example a 74°F target appears as 23.3°C, and a 0.5°F tolerance as 0.28°C.

The low setpoint must be lower than the high setpoint. A set of damper switches can belong to only one zone. Adding a second zone with the same switches is rejected as "already configured".

The initial target temperatures and mode apply only when the zone is first created. After that, change them on the thermostat card. The zone remembers all of its setpoints across restarts: the single target and the low/high, whichever mode it's in.

### Changing settings later

Open **Settings → Devices & Services → Damper Thermostat**, pick the entry, and click **Configure**.

- **Global Settings**: all four fields can be changed. Every zone reloads automatically and picks up the new values.
- **A zone**: you can change the name, temperature sensors, humidity sensors (clear the field to remove them), main thermostat, actuator switches, and cold and hot tolerance. The zone reloads after you save.

Setpoints and mode are changed on the thermostat card. The reverse toggle and the fan modes are entities on the zone's device page (see below).

## Entities created per zone

All of these belong to the zone's device:

| Entity | Type | Category | Purpose |
|--------|------|----------|---------|
| *Zone name* | Climate | – | The zone thermostat |
| Reverse Heat/Cool Range | Switch | Configuration | Swaps which Heat/Cool setpoint is used for heating and which for cooling |
| Heat Fan Mode | Select | Configuration | Damper behavior while the main system is in Heat mode but only running the fan |
| Cold Fan Mode | Select | Configuration | Damper behavior while the main system is in Cool mode but only running the fan |
| Actuator Switch | Sensor | Diagnostic | `Open` if any of the zone's damper switches is on, otherwise `Close` |
| Cold Tolerance | Sensor | Diagnostic | The configured cold tolerance, in Home Assistant's unit |
| Hot Tolerance | Sensor | Diagnostic | The configured hot tolerance, in Home Assistant's unit |

The climate entity also exposes `actuator_switch`, `cold_tolerance` and `hot_tolerance` as attributes. Its **action** shows what the zone itself is getting:
- **Off**: the zone is in Off mode.
- **Idle**: the zone's damper is closed.
- **The main thermostat's action** (heating, cooling, fan, idle and so on): the damper is open.

## How it works

The zone re-checks its damper whenever any of these change: a zone sensor, the main thermostat, the zone's damper switch (when someone else changes it), a setpoint, the mode, the reverse toggle, or a fan mode. Nothing happens until the zone has its first temperature reading.

When a zone has several temperature sensors, a sensor that goes unavailable or stops reporting a number is left out of the average until it's back.

By default the damper is **open**. It is closed when any of the conditions below applies. The one exception is **Auto** mode, where the damper always stays open.

### Modes

In the table, *T* is the zone temperature (the sensor average).

| Zone mode | Damper closes when |
|-----------|--------------------|
| **Heat** | The main system is heating (or preheating) and T ≥ target + hot tolerance. Also whenever the main thermostat is in **Cool** mode. |
| **Cool** | The main system is cooling and T ≤ target − cold tolerance. Also whenever the main thermostat is in **Heat** mode. |
| **Heat/Cool** | The main thermostat is in Heat mode and heating, and T ≥ low + hot tolerance. Or the main thermostat is in Cool mode and cooling, and T ≤ high − cold tolerance. With **Reverse Heat/Cool Range** on, the setpoints swap: heating runs until T ≥ high + hot tolerance, and cooling until T ≤ low − cold tolerance. |
| **Auto** | Never. The damper stays open and the main thermostat decides everything. The card shows the main thermostat's target, and the zone target can't be changed in this mode. |
| **Off** | Switching to Off closes the damper once. After that the zone leaves its damper alone until you pick another mode. |

The zone thermostat also supports turn off, turn on and toggle (`climate.turn_off`, `climate.turn_on`, `climate.toggle`). Turning it on returns it to the mode it was in before Off, even across restarts. A zone that has never been on starts in Auto.

The damper also stays open while the main system is idle (unless one of the rules above applies). It reopens as soon as the closing condition stops being true. There is no extra gap between the close and reopen points.

### Fan behavior

When the main thermostat is in **Heat** mode but its action is `fan`, **Heat Fan Mode** applies. When it is in **Cool** mode with action `fan`, **Cold Fan Mode** applies.

| Fan mode | Damper |
|----------|--------|
| **Auto** | The fan setting adds no rule of its own. The other rules still apply. |
| **Off** | Closes while only the fan is running. |
| **Smart** | Closes only if the zone is already warm enough (Heat Fan Mode) or cool enough (Cold Fan Mode). It uses the same thresholds as the zone's mode (see the table above). |

Smart compares against the setpoint the zone shows for its mode:
- **Heat**: warm enough at target + hot tolerance.
- **Cool**: cool enough at target − cold tolerance.
- **Heat/Cool**: warm enough at low + hot tolerance, cool enough at high − cold tolerance. The Reverse toggle swaps low and high.

A zone in Auto mode ignores the fan settings and stays open.

### When a zone can't decide

A zone can't work out what its damper should do while:
- the main thermostat is unavailable, unknown or missing, or
- none of its temperature sensors has a valid reading. The card then shows no current temperature.

The zone then leaves its dampers where they are. If this lasts **10 minutes**, it opens them, so the house gets air the way it would without zoning. Once the main thermostat or a sensor is back, the zone takes over again at once. A zone in Off mode is left alone. The log gets one warning when a zone starts holding, another if it opens its dampers, and an info line when it recovers. During startup the zone holds quietly while the main thermostat and sensors load.

### Damper limit and priority

The global list sets the priority of each damper (first = highest), and **Global Maximum Switches Off Limit** caps how many can be closed at once. When a zone wants to close its damper:

1. If fewer dampers than the limit are closed, it closes.
2. Otherwise, it looks for a closed damper with **lower** priority than its own, starting from the bottom of the list. It opens that damper first, then closes its own.
3. If there is no lower-priority damper to open, the damper stays open.

So higher-priority zones can always close, at the cost of lower-priority zones. The number of closed dampers is meant to never go above the limit.

### Example

Global Settings:

```text
Global Actuator Switches List:
  1. switch.master_bedroom_damper   (highest priority)
  2. switch.living_room_damper
  3. switch.guest_bedroom_damper    (lowest priority)
Global Maximum Switches Off Limit: 2
```

Zone:

```text
Name:                 Master Bedroom
Temperature Sensor(s): sensor.master_bedroom_temperature, sensor.master_bedroom_temperature_2
Humidity Sensor:      sensor.master_bedroom_humidity
Main Thermostat:      climate.main_hvac
Actuator Switch:      switch.master_bedroom_damper
Initial HVAC Mode:    heat_cool  (low 70°F, high 76°F)
```

Suppose the guest bedroom and living room dampers are both closed (2 of 2). When the master bedroom reaches its setpoint, it opens the guest bedroom damper and then closes its own.

## Known limitations

- **The main thermostat should be in Heat or Cool mode.** Heat/Cool zones and the fan settings look at the main thermostat's mode. If the main thermostat runs in its own heat_cool or auto mode, they never close the damper.
- **The damper limit can be exceeded.** Switch commands are sent without waiting for them to finish. So when several zones close at the same moment, for example as heating or cooling starts, more dampers than the limit can end up closed. They stay closed until one of those zones wants air again. A zone with several damper switches can go over the limit the same way.
- **Some dampers aren't counted toward the limit:**
  - If the Global Settings entry is missing, no limit applies.
  - A damper that isn't in the global list doesn't count.
  - A closed damper that is unavailable doesn't count.
- **Dampers can bounce between zones.** When a zone opens a lower-priority damper to make room, the zone that owns that damper may close it again.
- **A zone with several dampers can stay partly closed.** If something else closes one of them, the zone doesn't reopen it while another of its dampers is open.
- **No gap between closing and reopening.** If a sensor hovers right at the threshold, the damper can open and close often.
- **`climate.set_temperature` ignores `hvac_mode`.** In Auto mode, setting a target temperature has no effect.
- **Setup accepts some mistakes:**
  - Two zones whose damper lists overlap. Only an identical list is rejected.
  - A zone without temperature sensors or damper switches.
  - A zone picked as its own main thermostat.

## Troubleshooting

**"Actuator Switch should be added to the global list first"**
Add the switch to **Global Actuator Switches List** (Global Settings → Configure), then add or edit the zone again.

**"Device is already configured"**
Another zone already uses the same damper switch or switches.

**Damper doesn't move**
- Check that the switch responds to manual on/off in **Developer Tools → Actions**.
- Check the zone's mode. In Auto mode the damper is always open; in Off mode it isn't controlled.
- If the damper should close but doesn't, the limit has probably been reached and no lower-priority damper can be opened. Look for "Cannot turn off actuator" in the debug log.

**Temperature doesn't update**
Check the sensors in **Developer Tools → States**. They must report plain numbers.

**Zone doesn't react to the main thermostat**
Make sure the main thermostat shows an `hvac_action` attribute and that its mode is `heat` or `cool` (see Known limitations).

### Debug logging

```yaml
logger:
  logs:
    custom_components.damper_thermostat: debug
```

## Contributing

Pull requests are welcome. CI validates the integration with [hassfest](https://github.com/home-assistant/actions).

## License

MIT. See [LICENSE](LICENSE).

## Support

Please [open an issue](https://github.com/ssalahi/damper-thermostat/issues) on GitHub.

## Changelog

### Unreleased
- Celsius support. Sensor readings are converted from the unit each sensor reports, and the main thermostat's target from Home Assistant's unit. The thermostat card, the setup and options forms, the tolerance sensors and the tolerance attributes show Home Assistant's unit. Before, a Celsius system had its °C readings treated as °F. Settings are still saved in °F, so existing zones keep their values.
- The zone thermostats support `climate.turn_on`, `climate.turn_off` and `climate.toggle`. Turning on returns to the last mode the zone was in before Off.
- The Heat Fan Mode and Cold Fan Mode selects show `Auto` instead of `FanMode.AUTO`.
- After a zone reloads, its first decision now uses the restored Reverse Heat/Cool Range and fan mode settings. Before, it could briefly move the damper the wrong way.
- In Auto mode, setting a target temperature no longer changes the Heat/Cool target right after a zone is created.
- Reloading a zone no longer leaves a leftover startup listener behind.
- Entities no longer poll; they update only when something changes. The tolerance sensors have a unit, and the integration is now classed as calculated.

### 1.1.0
- Installs through the Home Assistant Marketplace, which replaced HACS in 2026.11. The manifest now lists the Climate › Thermostats & heating category for the Marketplace filters, and `hacs.json` no longer has keys the Marketplace ignores.
- A zone whose main thermostat is unavailable, or whose temperature sensors all have no valid reading, now leaves its dampers as they are and opens them after 10 minutes. Before, it logged an error on every update and its dampers stayed wherever they were, with no limit.
- A temperature or humidity sensor that goes unavailable now drops out of the zone's average. Before, the zone kept using its last reading, even when every sensor was dead.
- The zone now handles a main thermostat that has no single target temperature, for example in heat_cool or off mode, or that reports no `hvac_action`. Before, these logged an error and the zone stopped reacting to the main thermostat.
- No more "Main thermostat … not found" warnings during startup.

### 1.0.3
- The zone's action now shows **idle** while its damper is closed, and **off** in Off mode. Before, it always copied the main thermostat's action. The icon follows the same rule.
- Updated the climate entity to Home Assistant's `native_*` temperature API, ahead of the old one being removed in 2027.11. This removes the deprecation warnings from the log. Setpoints are now restored after a restart in the right unit, and dropped if they fall outside the min/max range.
- Smart fan mode now uses the setpoint the zone shows for its mode. Before, it always used the Heat/Cool low/high setpoints, which are hidden in Heat and Cool mode.
- Every setpoint now survives a restart in every mode. Before, low/high were lost outside Heat/Cool mode, and the single target was lost in Heat/Cool mode.

### 1.0.2
- New icon (a louvered damper inside a warm/cool thermostat dial) with light and dark versions at the sizes Home Assistant expects
- `install.sh` now installs the `translations/` and `brand/` folders and works from any directory

### 1.0.1
- Global Settings entry: a shared damper priority list, the damper limit, and min/max setpoints
- Reverse Heat/Cool Range switch per zone
- Heat Fan Mode and Cold Fan Mode selects (`Auto`, `Smart`, `Off`)
- Diagnostic sensors for damper state and tolerances
- Global Settings changes now take effect and reload all zones
- A cleared humidity sensor now stays removed
- Minimum Home Assistant version raised to 2026.11.0

### 1.0.0
- Initial release: multi-sensor averaging, main thermostat coordination, priority-based damper limit, Heat/Cool/Auto/Heat-Cool/Off modes, state restore, UI configuration
