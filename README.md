<p align="center"><img src="docs/images/icon.png" width="96" alt=""></p>

<h1 align="center">House inertia</h1>

<p align="center"><b>Know how your house really behaves: how fast each room cools down, when to restart the heating,
and which room will be cold tonight, learnt from the data Home Assistant already records.</b></p>

<p align="center">
<a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=lenoxys&repository=ha-house-inertia&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open in HACS"></a>
</p>

![The panel: the deviation to the setpoint over the last 24 h and a 48 h projection with the weather forecast](docs/images/panel.png)

<p align="center"><img src="docs/images/onboarding.gif" width="420" alt="The guided setup, from the energies to the result"></p>
<p align="center"><sub>The guided setup (design mock-up, example numbers).</sub></p>

## Why

A house is not a thermostat. Stop the heating and the walls keep giving heat back for hours; light a stove and the
room keeps rising long after it goes out. That lag, the **inertia**, decides when your heating should restart and
whether the bedroom will be warm at 7 am. House inertia measures it, room by room, with the data Home Assistant already
records. No new hardware.

## What you get

- 🏠 **A sidebar panel:** each room's deviation to its setpoint over the last 24 h and a **48 h projection** with the
  weather forecast, stove fires detected from the data, doors, sun.
- 🌡 **Advice every 30 minutes** as entities: the latest restart of the heating, which room will be cold tonight, how
  much the stove saves. [All entities →](docs/entities.md)
- 🎛 **Control by presets** *(0.4, in progress)*: House inertia switches your thermostats between their own presets
  (comfort, reduced, away, vacation), with the weather, the sun, the stove, your alarm and a burner short-cycle guard.
  It starts in **simulation** and sends nothing until you say so.
- 📈 **Savings, without promises:** a real counter that starts at zero, and a range for your last 10 days replayed.

![A room: the projection and the effect of each heat source](docs/images/room.png)

## Install

1. Add it with the HACS button above, then restart Home Assistant.
2. Settings → Devices & services → **Add integration** → *House inertia*.
3. Open the **Inertia** panel: a guided assistant finds your rooms, thermostats, energies and meter, tests them on
   your last 10 days and only asks what the data cannot decide. [The assistant, step by step →](docs/setup.md)

The first results come after 3 days of history; a room is learnt after 14 days. Rooms that are not reliable yet are
greyed out instead of showing a wrong number.

## Works with your setup

Radiator valves, electric heaters, underfloor heating, a central circuit, a wood stove, a buffer tank, solar thermal,
a house power meter. Alongside RoomMind, Better Thermostat or your own automations: it only reads until you turn
control on. [Details →](docs/how-it-works.md)

## Documentation

| | |
|---|---|
| [The assistant](docs/setup.md) | Every step, the presets, solar thermal, the burner guard, the result screen |
| [Entities and preheat](docs/entities.md) | What each entity tells you, the optional preheat switch |
| [How it works](docs/how-it-works.md) | The model, the data, what it works with |
| [Research notes](docs/research.md) | The building-identification guidelines it follows |
| [Design mock-up](docs/mockup/parcours.en.html) | The assistant, clickable (open it in a browser) |

## Status

Experimental: the figures improve with weeks of data, and a house heated by a thermostat in a single room is hard to
read in that very room. Issues and feedback are welcome.
