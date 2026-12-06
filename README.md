# House inertia

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=lenoxys&repository=ha-house-inertia&category=integration)

> Experimental (0.1.x): the per-room figures need 2 to 4 weeks of data; rooms not reliable yet are greyed out in the panel.

Home Assistant integration that learns the thermal inertia of each room from the recorder and shows, in a
sidebar panel, the deviation to the setpoint over the last 24 h and a 48 h projection with its uncertainty.

- **Setup:** Settings → Devices & services → Add → *House inertia*. The diagnosis finds the rooms (areas with a
  thermometer or a thermostat), the outdoor sensor, the weather, a central heating circuit and the stove, tests
  them on the last 10 days and only asks what the data cannot decide. *Configure* runs it again.
- **Model:** per room, a second-order linear model (ARX) fitted on hourly means, inputs kept only when they act;
  slow time constant τ, equilibrium temperature, error measured on held-out days (IEA EBC Annex 58 ST3b).
  The first fit comes after 72 h; it is considered learnt after 14 days. Hourly data is kept 120 days.
- **Grey box:** per zone a stochastic two-node model (room, mass) with an unknown-heat state (stove, people) is
  fitted by Kalman maximum likelihood then on its 24 h free-run error (`greybox.py`); it replaces the ARX for a zone
  when its held-out 24 h error is lower. The whole circuit-heated house is fitted the same way with energies in kW:
  the circuit's kW/K from the buffer's energy balance (burner 25 kW, 4 probes, solar circuit), the electricity of the
  grid meter less the metered heaters; it reports UA, C, tau and the kWh of oil, circuit, electricity, sun and stove.
  The stove's estimated kW is a band under the panel's chart.
- **Panel:** *Inertie / Inertia* in the sidebar.
- **Advice** (every 30 min, from the house's grey box and the weather forecast): the latest restart of the circuit
  that keeps the house's usual temperature at the wake-up hour, with and without the stove, and the circuit heat the
  stove saves tonight; per reliable room its minimum before the wake-up and the hours back to its setpoint. Shown in
  the panel and as entities (*Relance conseillée*, *Poêle : chaleur de circuit évitée*, *Inertie maison*, per room
  *inertie*, *minimum prévu*, *retour à la consigne*, *froid prévu* under the cold threshold). Nothing is written to
  the heating: automations decide. Wake-up hour and cold threshold are set in the diagnosis.

Check on a real installation (read only): `uv run --with websockets python scripts/check_real.py .env [days]`.
