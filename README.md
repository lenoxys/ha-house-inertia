# House inertia

Home Assistant integration that learns the thermal inertia of each room from the recorder and shows, in a
sidebar panel, the deviation to the setpoint over the last 24 h and a 48 h projection with its uncertainty.

- **Setup:** Settings → Devices & services → Add → *House inertia*. The diagnosis finds the rooms (areas with a
  thermometer or a thermostat), the outdoor sensor, the weather, a central heating circuit and the stove, tests
  them on the last 10 days and only asks what the data cannot decide. *Configure* runs it again.
- **Model:** per room, a second-order linear model (ARX) fitted on hourly means, inputs kept only when they act;
  slow time constant τ, equilibrium temperature, error measured on held-out days (IEA EBC Annex 58 ST3b).
  The first fit comes after 72 h; it is considered learnt after 14 days. Hourly data is kept 120 days.
- **Panel:** *Inertie / Inertia* in the sidebar.

Check on a real installation (read only): `uv run --with websockets python scripts/check_real.py .env [days]`.
