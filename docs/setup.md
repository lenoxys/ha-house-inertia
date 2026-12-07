# Setup: the guided assistant


> **In progress (0.4).** The assistant and the automatic control below are designed and mocked up
> ([`mockup/parcours.en.html`](mockup/parcours.en.html), open it in a browser); they are being built. The pictures
> are that mock-up, with example numbers. Today (0.3) the setup is the one-click diagnosis described at the end of
> this section.

1. Install with the HACS button above, then restart Home Assistant.
2. Settings → Devices & services → **Add integration** → *House inertia*, then open the **Inertia** panel: the
   assistant starts there.

The assistant asks one question per screen, with what it found already selected, and tells you *why* it asks:

| | |
|---|---|
| ![Which energies heat the house](images/wizard-1-energies.png) | **Your energies** (wood, electricity, oil, gas, solar), then **what each room is for**, then **what heats each room** (drag a heating mode onto its rooms) and which energy feeds it. |
| ![Which rooms and what they are for](images/wizard-2-rooms.png) | Rooms that are not heated are ignored. A buffer tank asks for the burner's power and the tank's volume, with the units you prefer (kW / W / BTU/h, L / m³ / gal). |

Then the **analysis**: no Back or Next button, a progress ring while your last 10 days are read and every room is
tested. The step before it has a green *Analyse* button, to show that what follows is a computation, not a form.
Back from the results skips the analysis instead of replaying it.

The last questions:

![When do you want to be warm](images/wizard-3-schedule.png)

- **When do you want to be warm?** Hours for weekdays and for weekends, **guessed from your electricity meter**
  (what moves at each hour of the day: hobs, kettle, lights) and shown on a small chart so you can check them.
  Unchecking *Create the schedule* hides its details. A *house is empty* entry takes your alarm panel (armed away or
  vacation).
- **How is the house driven?** Not by setpoints: by the **presets** your thermostats already have (`home`, `sleep`,
  `away`, `vacation`; `comfort`, `eco`; the ÖkoFEN eco modes). You check the match between a situation (comfort,
  reduced, away, vacation) and each preset, and which thermostats may be driven.

![Driving the house with presets](images/wizard-4-presets.png)

- **Solar thermal first** (shown only when found): on a sunny day the house stays in *reduced* in the morning so that
  the burner does not start just before the collectors charge the buffer; on a grey day it goes to comfort earlier.
- **Protect the burner** (oil or gas): minimum run and minimum stop times, so that it does not start for 10 minutes,
  stop and start again (fumes, gases, wear). The assistant shows your real last 14 days of burner runs.
  The boiler decides for itself: House inertia acts on what triggers it (no *reduced* preset while it runs, no new
  heat demand just after a stop, demands grouped in fewer, longer blocks).

### The result

![The last screen: what was created and the savings so far](images/wizard-5-done.png)

The last screen lists what was created and shows two things, **without promising anything**:

- **Savings achieved**: a real counter, starting at 0 on the evening you activate it. Each night it compares what the
  house consumed with what the previous programme would have; it can stay at zero on mild days.
- **Your last 10 days, replayed in the model**: a range (for example 10 to 25 % less night heating), counted only when
  the morning temperature is the same. An estimate with a margin of error, not a guarantee.

**Control is off until you turn it on.** It starts in *simulation*: it computes and logs what it would do, and sends
nothing to your thermostats. A *Control* switch stops everything at any time, and changing a preset by hand pauses it
for 2 hours. The boiler's circulator and valves are never driven directly: the boiler and the radiator heads react to
the presets.

### Setup today (0.3)

The **diagnosis** finds your rooms (areas with a thermometer or a thermostat), the best thermometer of each, the
outdoor sensor, the weather, a central heating circuit and a stove, then tests them on your last 10 days. It shows
what each heat source does to each room and only asks what the data cannot decide, with the best guess selected.
You set your wake-up time and the cold threshold. The first results come after 3 days of history; a room is considered
learnt after 14 days. Rooms that are not reliable yet are greyed out instead of showing a wrong number. *Configure*
runs the diagnosis again.


[← Back to the README](../README.md)
