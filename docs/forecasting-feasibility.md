# Forecasting feasibility

Audited 25 October 2026 against the Neon database this app already uses. No predictor was built.

## What is stored

One season is loaded: **2026**.

| Item | Count |
|---|---|
| Races on the calendar | 23 |
| Races with stored grand prix results | 17 |
| Result rows | 374 |
| Result rows with a numeric finish | 374 (none are null) |
| Result rows with a starting grid | 374 (none are null, none are 0) |
| Result statuses | Finished 187, Lapped 109, Retired 71, Did not start 7 |
| Driver standings rounds | 1 (the latest round only) |
| Constructor standings rounds | 1 |
| Sprint sessions on the calendar | 6 |
| Sprint result rows | 0 |
| Qualifying classification rows | 0 |

The six races without results are the ones still scheduled: United States, Mexico City, Brazil, Las Vegas, Qatar, Abu Dhabi.

## What the numbers mean

Jolpica is ingested for the current season only (`JOLPICA_SEASON` defaults to current). The standings request stores the latest round, not a round-by-round championship history.

Summing `race_results.points` does not match the latest official driver standings. Example from this database: Antonelli has 309 grand prix points stored and 340 in the latest standings. The gap is consistent with sprint points. Sprint sessions exist on the calendar. Sprint results are not modelled.

`grid_position` is the published starting grid. It is complete for 2026 results. It is not a qualifying classification: penalties and pit-lane starts move the grid. There is no qualifying result table.

Source terms: Jolpica-F1 is non-commercial CC BY-NC-SA 4.0. A forecast product that redistributes derived standings still has to respect that licence. This audit does not clear commercial use.

## Recommendation

**No-go for a predictor in this codebase, on this coverage.**

Seventeen races from a single season, with sprint points missing, is not enough history for a chronological train/validation/test split that means anything. A model fit on part of 2026 and scored on the rest of 2026 would mostly memorise this year's cars.

## If coverage grows

One target worth defining later, and not before several full seasons exist:

**Target:** whether a driver finishes in the points (yes/no), predicted before the race.

That is a band, not a winner pick. It is easier to score than exact position and it does not pretend to be pace.

**Features that would be allowed:** results and grids from earlier rounds only, season, round number, constructor identity, and the count of prior retirements. Nothing from the race being predicted. No sprint points until sprint results are stored. No article text in the numeric model. A language model could explain the calculated probability afterwards. It must not invent the number.

**Split:** train on earlier seasons, validate on the next season, test on the season after that. Do not shuffle races. Do not train and test inside the same 2026 sample.

**Baseline:** the driver's points-finish rate over the previous five completed races, or the constructor's rate if the driver has fewer than five starts. Report accuracy and Brier score against that baseline. A model that does not beat it is not shown.

**Do not start** until at least three complete seasons of grand prix results, and sprint results if the target uses championship points, are in the database.
