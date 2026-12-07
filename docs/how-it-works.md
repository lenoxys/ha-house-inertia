# How it works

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

## The method

The methods follow the IEA EBC Annex 58 guidelines on building thermal identification ([notes](research.md)):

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


[← Back to the README](../README.md)
