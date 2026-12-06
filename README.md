<p align="center"><img src="docs/images/icon.png" width="96" alt=""></p>

<h1 align="center">House inertia</h1>

<p align="center"><b>Know how your house really behaves: how fast each room cools down, when to restart the heating,
and which room will be cold tonight, learnt from the data Home Assistant already records.</b></p>

<p align="center">
<a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=lenoxys&repository=ha-house-inertia&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open in HACS"></a>
</p>

![The panel: the deviation to the setpoint over the last 24 h and a 48 h projection with the weather forecast](docs/images/panel.png)

## Why

A house is not a thermostat. Stop the heating and the walls keep giving heat back for hours; light a stove and the
room keeps rising long after it goes out. That lag, the **inertia**, decides when your heating should restart, how
early it may stop and whether the bedroom will be warm at 7 am. House inertia measures it, room by room, without any
new hardware.

## What you get

- **A sidebar panel** showing, per room, the deviation to the setpoint over the last 24 h and **projected 48 h ahead**
  with the weather forecast, its uncertainty band, and whether the room is *charging* (it will keep rising) or
  *releasing* (it will keep falling).
- **Events on the timeline:** stove fires (detected from the data, no sensor needed), heating, setpoint changes,
  doors and windows, sun.
- **The energy balance of the house:** heat loss (W/K), thermal capacity (kWh/K), time constant, and how much heat
  came from the heating circuit, electricity, the stove and the sun.
- **Advice every 30 minutes**, as entities you can use in your own automations:

  | Entity | What it tells you |
  |---|---|
  | Advised restart | The latest time to restart the heating and still have the usual temperature at wake-up, with and without the stove |
  | Stove: circuit heat saved | How much heating the stove saves tonight (kWh) |
  | House inertia | The house's time constant, heat loss and capacity |
  | *Room* inertia | The room's time constant |
  | *Room* expected minimum | The lowest temperature expected before wake-up, and when |
  | *Room* back to setpoint | Hours until the room is back within 0.5 °C of its setpoint |
  | *Room* cold expected | On when the room will fall under your cold threshold before wake-up |
  | *Room* preheat | Switch, off by default: restarts the room's heating ahead of its next comfort block |

  Nothing is written to your heating unless you ask for it (see *Preheat* below).

- **Preheat, optional:** each room with a thermostat gets a *preheat* switch, off by default. On, House inertia sets
  the room's thermostat to its comfort temperature just early enough before the next comfort block, from what it
  learnt of the room. Comfort blocks come from a [schedule helper](https://www.home-assistant.io/integrations/schedule/)
  of the room, or from the steps of the thermostat's own setpoint (eco 18 °C → comfort 20 °C). Never for a room that
  is not reliable yet, never more than 6 h ahead, and never on a central heating circuit's thermostat.

![A room: the projection and the effect of each heat source](docs/images/room.png)

## Setup in one click, no form to fill

1. Install with the HACS button above, then restart Home Assistant.
2. Settings → Devices & services → **Add integration** → *House inertia*.
3. The **diagnosis** finds your rooms (areas with a thermometer or a thermostat), the best thermometer of each, the
   outdoor sensor, the weather, a central heating circuit and a stove, then tests them on your last 10 days. It shows
   what each heat source does to each room and only asks what the data cannot decide, with the best guess selected.
   You set your wake-up time and the cold threshold.

The first results come after 3 days of history; a room is considered learnt after 14 days. Rooms that are not reliable
yet are greyed out instead of showing a wrong number. *Configure* runs the diagnosis again.

## Works with your setup

- **Any heating:** radiator valves, electric heaters with a power sensor, underfloor heating, a central circuit
  (a thermostat with a flow temperature sensor), a wood stove with or without a sensor.
- **Energy in kWh when it can:** a buffer tank (its device's temperature probes), the burner that charges it and a
  solar circuit are found by their names in English, French or German; you give the burner's power and the tank's
  volume. A house power meter (grid, Linky…) counts the electricity. Without any of them the house's figures are
  given the way [RoomMind](https://github.com/snazzybean/roommind) does: degrees per hour lost at 10 °C from outdoors.
- **Alongside a controller:** House inertia only reads by default, so it can run next to RoomMind, Better Thermostat
  or your own automations and tell you what they do to the house.

## How it works

The methods follow the IEA EBC Annex 58 guidelines on building thermal identification ([notes](docs/research.md)):

- **Per room:** a second-order linear model fitted on hourly means. An input (radiators, electric heater, stove, sun,
  doors, neighbour rooms) is kept only when it measurably acts; the error is measured on held-out days and graded
  (good, fair, not reliable yet).
- **Per room and for the whole house:** a stochastic grey-box model (air, thermal mass and an unknown heat state for
  the stove and people), fitted by Kalman maximum likelihood. With a buffer tank and a burner signal, the heating
  circuit's power comes from the buffer's energy balance, so the house's figures are in real kW and kWh.
- **Projection:** outdoor temperature and clouds from the forecast, the sun's position, your setpoint and stove
  habits, the heating emulated as a thermostat.

Hourly data is kept for 120 days, past the recorder's retention. Everything runs locally, in pure Python, with no
dependency.

## Status

Experimental: the figures improve with weeks of data, and a house heated by a thermostat in a single room is hard to
read in that very room. Issues and feedback are welcome.
