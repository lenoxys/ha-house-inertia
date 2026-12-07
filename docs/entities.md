# Entities and preheat

Advice refreshed every 30 minutes, as entities for your own automations.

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


## Preheat (optional)

each room with a thermostat gets a *preheat* switch, off by default. On, House inertia sets
  the room's thermostat to its comfort temperature just early enough before the next comfort block, from what it
  learnt of the room. Comfort blocks come from a [schedule helper](https://www.home-assistant.io/integrations/schedule/)
  of the room, or from the steps of the thermostat's own setpoint (eco 18 °C → comfort 20 °C). Never for a room that
  is not reliable yet, never more than 6 h ahead, and never on a central heating circuit's thermostat.


[← Back to the README](../README.md)
