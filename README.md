<p align="center">
  <img src="custom_components/lotuslamp/brand/icon.png" alt="LotusLamp X" width="140">
</p>

# LotusLamp X – Home Assistant Integration

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Validate](https://github.com/x1marc/homeassistant-lotuslamp/actions/workflows/validate.yml/badge.svg)](https://github.com/x1marc/homeassistant-lotuslamp/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**🇩🇪 [Deutsche Anleitung](README.de.md)**

<p align="center">
  <b>☕ Do you like this project? Buy me a coffee!</b><br><br>
  <a href="https://buymeacoffee.com/x1marc"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="60"></a>
</p>

Controls Bluetooth lamps and LED strips made for the **LotusLamp X** app directly from Home Assistant. **No app, no cloud, no account.**

- 🔍 **Finds lamps by itself**, even if only a Shelly receives them
- 🌈 **Smooth transitions** for switching, brightness and colour, although the lamps have none of their own
- 🔥 **19 extra effects** such as candle, fireplace, northern lights or sunrise, plus the effects built into the lamp
- 🎚️ **Adjustable** effect speed, transition time and colour order
- 💬 **Clear messages** when a lamp cannot be reached, including the reason

## Contents

- [Requirements](#requirements)
- [Supported lamps](#supported-lamps)
- [Installation](#installation)
- [Setup](#setup)
- [Entities](#entities)
- [Effects](#effects)
- [Transitions](#transitions)
- [Examples](#examples)
- [Good to know](#good-to-know)
- [Troubleshooting](#troubleshooting)
- [Reporting a problem](#reporting-a-problem)

## Requirements

- Home Assistant **2026.3** or newer
- A Bluetooth receiver near the lamp. Not every receiver can do everything:

| Receiver | Finds the lamp | Switches the lamp |
|---|:---:|:---:|
| ESPHome Bluetooth proxy with `active: true` | ✅ | ✅ |
| Bluetooth adapter on the Home Assistant machine | ✅ | ✅ |
| Shelly as Bluetooth proxy | ✅ | ❌ only listens |

You need at least one receiver that can also switch. If there is none in range, the integration tells you so.

The matching part of an ESPHome configuration:

```yaml
esp32_ble_tracker:

bluetooth_proxy:
  active: true
```

## Supported lamps

The integration recognises a lamp by its Bluetooth name. It has to start with one of these:

`ELK-` · `ELK~` · `ELK#` · `MELK` · `ELBU-O` · `LED LIGHT STRIP` · `YD-BLEDW` · `HX6-BLEDWB`

Depending on the model you get colour, white, colour temperature or only brightness. A few names that match the list belong to models the integration does not know; those are not offered.

**Tested with real lamps:** `ELK-BLEDOM`. The other models follow the behaviour of the app but have not been tried yet. [Tell me](https://github.com/x1marc/homeassistant-lotuslamp/issues) whether yours works!

**Not possible:** `ELK_BULB1`, `ELK_BULB2`, `ELK_BTCWCT…` and `ELK_TA`. These only react to Bluetooth broadcasts, which Home Assistant cannot send.

## Installation

### With HACS (recommended)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=x1marc&repository=homeassistant-lotuslamp&category=integration)

Or by hand:

1. In HACS, open **⋮ → Custom repositories**.
2. Enter `https://github.com/x1marc/homeassistant-lotuslamp`, choose the type **Integration** and add it.
3. Search for **LotusLamp X** and download it.
4. Restart Home Assistant.

### Without HACS

Copy the folder `custom_components/lotuslamp` into the `custom_components` folder of your Home Assistant configuration and restart.

## Setup

1. **Close the LotusLamp X app** on all phones. A lamp accepts only one connection.
2. Open **Settings → Devices & services**. Found lamps are listed under *Discovered*.
3. Click **Add** and confirm.

If the lamp is not listed, choose **Add integration → LotusLamp X**. This shows all lamps in range.

Every lamp is added on its own. The last characters of the name are the end of its Bluetooth address, so you can tell several lamps apart.

## Entities

| Entity | What it does | Range | Default |
|---|---|---|---|
| **Light** | On/off, brightness and, depending on the lamp, colour, white, colour temperature and effects | | |
| **Effect speed** | Speed of all effects, also while one is running | 0–100 % | 50 % |
| **Transition time** | Duration of the transition when switching and changing brightness or colour | 0–1 s, in steps of 0.1 | 0.5 s |
| **Transition steps per second** | How finely a transition is divided | 5–40 | 30 |
| **Colour order** | Corrects lamps that mix up red, green and blue. The lamp remembers it. | RGB, RBG, GRB, GBR, BRG, BGR | |
| **Show error messages** | Shows a message in Home Assistant when the lamp cannot be reached. The log always has it. | on/off | off |
| **Signal strength** | How well the lamp is received, updated every minute. The attribute *Receiver* names the proxy or adapter. | dBm | |
| **Reception** | The same in words, see below | | |
| **Bluetooth receiver** | The proxy or adapter that is connected to the lamp. Without a connection, the one with the best reception. | | |
| **Connection** | Whether Home Assistant is connected to the lamp right now. It disconnects 30 seconds after the last command. | | |

Signal strength and reception look at the best receiver that can also **switch** the lamp. Shellys do not count.

| Reception | Signal strength | |
|---|---|---|
| Very good | -65 dBm or better | |
| Good | -66 to -75 dBm | |
| Borderline | -76 to -79 dBm | Switching may fail now and then |
| Weak | -80 dBm or less | Connections often fail, move the proxy closer |
| Unreachable | | No receiver that can switch hears the lamp |

While Home Assistant is connected to a lamp, the lamp is silent and the last value stays.

Which entities you get depends on the lamp. A pure white lamp has no colour order, for example.

## Effects

You choose effects in the light's dialog or with `effect` in an action. Actions use the name in `code font`.

### Played by Home Assistant

These work with every colour lamp:

| Mood | Nature | Party and events |
|---|---|---|
| Breathing `breathing` ¹ | Northern lights `aurora` | Party `party` |
| Heartbeat `heartbeat` ¹ | Ocean `ocean` | Christmas `christmas` |
| Candle `candle` | Forest `forest` | Halloween `halloween` |
| Fireplace `fireplace` | Lava `lava` | Police `police` |
| Romance `romance` | Thunderstorm `thunderstorm` | Television `television` |
| Pastel colours `pastel` | Sunrise `sunrise` ² | Rainbow `rainbow` |
| | Sunset `sunset` ² | |

¹ uses the colour you have chosen · ² runs once, for about 10 minutes at 50 % speed

While such an effect runs, the Bluetooth connection stays open. The app cannot connect during that time, and one connection slot of the proxy is in use.

### Built into the lamp

Jumps, cross-fades, fading single colours and strobes. The lamp plays them on its own, so they need no open connection. Which ones there are depends on the model.

> ⚠️ Strobe effects, *Police* and *Thunderstorm* flash. They can be a problem for people with photosensitive epilepsy.

## Transitions

The lamps cannot fade by themselves. The integration therefore sends many small steps in quick succession.

- **Not smooth enough?** Raise *Transition steps per second* up to 40, or use a longer transition time.
- **Does the lamp stutter or lag?** Lower the steps to 10–20.
- **Do you want it to change immediately?** Set the transition time to 0.

An action can bring its own `transition`, which may be longer than 1 second.

`ELK-BLEDD…` lamps drop fast commands. They always get fewer steps, whatever the setting.

## Examples

The entity names are examples; use your own.

**Fade to warm orange over 5 seconds**

```yaml
action: light.turn_on
target:
  entity_id: light.living_room_lamp
data:
  rgb_color: [255, 120, 20]
  brightness_pct: 60
  transition: 5
```

**Fireplace at sunset**

```yaml
alias: Fireplace in the evening
triggers:
  - trigger: sun
    event: sunset
actions:
  - action: light.turn_on
    target:
      entity_id: light.living_room_lamp
    data:
      effect: fireplace
```

**Wake-up light on weekdays**

```yaml
alias: Wake-up light
triggers:
  - trigger: time
    at: "06:20:00"
conditions:
  - condition: time
    weekday: [mon, tue, wed, thu, fri]
actions:
  - action: light.turn_on
    target:
      entity_id: light.bedroom_lamp
    data:
      effect: sunrise
```

**Stop an effect**

```yaml
action: light.turn_on
target:
  entity_id: light.living_room_lamp
data:
  effect: "off"
```

## Good to know

- **The lamps do not report their state.** Home Assistant shows what it sent last. It does not notice changes made with the remote control or the app.
- **The connection is closed 30 seconds after the last command**, so that you can still use the app. The first command after that takes a little longer. Effects played by Home Assistant keep the connection open.
- **After fading out, the lamp keeps its lowest brightness.** If you then switch it on with the remote control or the app, it is dark at first. Set the transition time to 0 if that bothers you.
- **Several lamps:** an ESPHome proxy can only hold a few connections at the same time, three by default. With many lamps, use more proxies.

## Troubleshooting

If a lamp does not react, look at **Settings → System → Logs** first: the reason is there. Turn on *Show error messages* at the device to see it directly on the dashboard. While it is off, automations and scripts also continue after a failed command; while it is on, they stop there.

| Problem | What helps |
|---|---|
| The lamp is not found | Check its power supply, close the app on all phones and move a receiver closer. |
| *"Only receivers that cannot connect … see the lamp"* | Only a Shelly or a passive proxy is in range. Put an ESPHome proxy with `active: true` near the lamp. |
| *"… the signal is too weak"* | Move the proxy or adapter closer to the lamp, or add a second proxy. Aim for -75 dBm or better (closer to 0). |
| *"The connection failed"* | Close the app and try again. The reason is in brackets, for example that all slots of the proxy are in use. |
| Red, green and blue are mixed up | Change the *Colour order* until the colours are right. |
| Transitions stutter | See [Transitions](#transitions). |

## Reporting a problem

Please [open an issue](https://github.com/x1marc/homeassistant-lotuslamp/issues) in English or German and attach the diagnostics: **Settings → Devices & services → LotusLamp X → ⋮ → Download diagnostics**. They show the model, who receives the lamp and how well, and the timing of the last transition. They do not contain the full Bluetooth address.

For a detailed log, add this to `configuration.yaml` and restart:

```yaml
logger:
  logs:
    custom_components.lotuslamp: debug
```

## Notes

This is a private project. It is not connected to the makers of the lamps or of the LotusLamp X app. Thanks to [elkbledom](https://github.com/dave-code-ruiz/elkbledom), which controlled lamps of this family in Home Assistant long before.

## License

[MIT](LICENSE)
