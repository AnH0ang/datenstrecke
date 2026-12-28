# Bike share

How a city bike share plans its days: how many trips each station will see, which bikes will break down, and which
tickets come first.

## Where to start

- [`trips`](flows/sources.yaml#trips) has every trip of both systems, cleaned. Most questions can be answered with it.
- [`station_days`](flows/demand.yaml#station_days) has one row per station and day, with the weather.
- [`demand_forecast`](flows/demand.yaml#demand_forecast) is the forecast for the coming week. It is written every night.

## The flows

| Flow | What it does |
| --- | --- |
| [Sources](flows/sources.yaml) | Reads the raw data and brings it into one shape |
| [Demand](flows/demand.yaml) | Forecasts the trips of each station |
| [Maintenance](flows/maintenance.yaml) | Predicts breakdowns and plans the workshop |
| [Triage](flows/triage.yaml) | Sorts the open tickets |
| [Reports](flows/reports.yaml) | Cleans up what citizens have written by hand |
| [Outlook](flows/outlook.yaml) | Says how the trips of each station, and of the whole city, go on |
| [Patterns](flows/patterns.yaml) | Finds kinds of trips, and trips that look odd |

## Good to know

- A bike goes to the workshop from the probability in the parameter `risk_threshold` on.
- `work_orders` is written into the fleet database, so a person approves it first.
- On a branch, the history is shorter and the archive is left out. That makes builds quick.
