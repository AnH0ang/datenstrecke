# Rules for this project

## Names

- A dataset is named after what one row stands for: `station_days` has one row for each station and day.
- A transform is named after what it does, with the verb first: `count_trips`, `fill_days`.
- A station is `station_id`, a bike is `bike_id`, and a day is `day`. Rename other names where the data comes in.

## How we build

- Read `trips` and `station_days`, and never the raw files again.
- Every table that people read has a `unique` check on its key and a description.
- Temperatures are in °C, rain is in mm, and the length of a trip is in minutes.

## Ask a person first

- Before you change `work_orders`: the workshop acts on it the same morning.
