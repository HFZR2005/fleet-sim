---
covers:
  - experiments/pipeline.py
  - scheduling/scheduler.py
  - commands/run_scenario.py
  - models/scenario.py
---

# How it fits together

Every question this simulator asks has the same shape. A street of homes, some with batteries, faces a day of half-hourly prices. Each battery is scheduled somehow. The question is always what that does: to the street's peak, to each home's bill, to the transformers, and, when the fleet is large, to the price itself.

So every run is one pipeline. What changes from run to run is which version of each stage is plugged in, and which runs are compared with which.

## One day, step by step

A **replication** is one random draw of the street: which households live there, and which of them own a battery. Within a replication, each day goes through the same three steps.

```mermaid
flowchart TD
    S["Scenario file"] --> D["Draw the fleet<br/><i>households, batteries, transformers</i>"]
    D --> Day

    subgraph Day ["Each day"]
        Dem["Give each home the day's demand<br/><i>diverse, or copies of the mean home</i>"]
        Dem --> Sch["Schedule the batteries<br/><i>a Scheduler</i>"]
        Sch --> Net["Add up imports through the network<br/><i>one root, or a transformer tree</i>"]
    end

    Day --> M["Measure each day, average over the days"]
    M --> CI["95% t-intervals across replications"]
```

The loop is written once, in `experiments/pipeline.py` (`simulate_days`). Three of its parts are chosen by the scenario:

| Part | Choices | Chosen by | Code |
| --- | --- | --- | --- |
| How batteries are scheduled | each home alone at historical prices; the market equilibrium, where the fleet's load moves the price | `scheduling` | `scheduling/` |
| The street | one unconstrained root; a tree of transformers with limits | `[network]` | `network/` |
| The homes on a day | each its own household; identical copies of the mean home | `mode` | `fleet_on_day` |

A **scheduler** takes a fleet and a day, and returns the prices every home is billed at and one or more **allocations**: complete sets of schedules, one per home. Scheduling each home alone gives one allocation. The market gives two, because the same equilibrium load can be shared out in two ways: the solver's own choice (`joint`), or each home planning alone at the equilibrium prices (`replanned`). Every allocation is evaluated on the network and measured, and results are kept under the allocation's name.

## The experiments around it

The pipeline says what happens on a day. An **experiment** says which runs to make and which to compare. Each pairs runs that share a replication's random seed, so that the comparison removes the luck of the draw (see [Experiments](experiments.md)).

| Experiment | When | What it compares | Code |
| --- | --- | --- | --- |
| Plain | `scheduling = "independent"`, no `[network]` | with against without batteries; diverse against identical homes; peak against penetration | `experiments/report.py`, `experiments/sweep.py` |
| Network | `scheduling = "independent"` with `[network]` | transformer overload with against without batteries, at each penetration | `experiments/network.py` |
| Market | `scheduling = "market"` | every national fleet size M against M = 0, on the same fleets, for each price model and clustering ρ | `experiments/market.py` |

`fleet-sim run-scenario` loads the file and hands it to the matching command in `commands/`, which runs the experiment, writes `frames.json`, `metadata.json` and `metrics.json`, and draws the figures.

## The packages, from the bottom up

Each package uses only the ones above it in this list, with one exception noted below.

| Package | Its job |
| --- | --- |
| `models/` | The vocabulary: every type that crosses a package boundary. Imports nothing else from the project. |
| `data/` | Fetch and cache external data: Agile prices, household demand, national demand, wind, gas and carbon prices. |
| `optimise/` | One home's cheapest schedule at given prices. |
| `network/` | Transformer trees, the flow through them, and overload. |
| `fleet/` | Draw a fleet from a seed; measure a solved day; frames for the viewer. |
| `prices/` | Price curves: fitting them, and the price a fleet faces when it adds load. |
| `scheduling/` | Ways to schedule a fleet-day, behind the `Scheduler` interface. |
| `experiments/` | The shared day loop, and the experiments built on it. |
| `commands/`, `render/`, `viz/` | The command line: run, print, draw. |

The exception is the price-curve calibration in `prices/`. It weights its fitting errors by when a fleet charges, so it runs a fleet through `experiments/`. The price response the market uses does not.

A topic that runs through several layers has a module of the same name in each. The market is `models/market.py` (its types), `scheduling/market.py` (the scheduler), `experiments/market.py` (the sweep), `commands/market.py` (the command) and `viz/market.py` (its figures); the network and the scenario follow the same pattern, and each `commands/run_*.py` has its view in `render/run_*.py`. So a name says what the module is about, and its package says which part of the job it does. Refer to one by both, as in `scheduling/market.py`.

## The scenario file

A scenario is a TOML file in `scenarios/`. Every top-level key is required.

| Key | Meaning |
| --- | --- |
| `n_homes` | Homes in the fleet |
| `penetration` | Share of homes with a battery, 0 to 1; a list sweeps it |
| `mode` | `"diverse"` (each home its own household) or `"identical"` (copies of the mean home) |
| `scheduling` | `"independent"` or `"market"` |
| `region` | Agile region letter, e.g. `"C"` for London |
| `start`, `end` | The civil days to run, inclusive |
| `seed` | Master seed; each replication derives its own from it |
| `replications` | Independent draws of the fleet; an interval needs at least 2 |
| `[battery]` | The battery catalogue the fleet draws from ([Assumptions](assumptions.md)) |
| `[network]` | Optional. Transformers, their sizing, and clustering ρ |
| `[market]` | Required exactly when `scheduling = "market"`: national fleet M, price models, solver settings |

## Extending it

The usual extensions, and where each goes.

**A new way to schedule, such as a coordinator.** Write a class in `scheduling/` with one method, `schedule(fleet, day) -> ScheduledDay`, returning the prices and its allocations under names of its own. Build it in the experiment that compares it; if a scenario should be able to ask for it by name, add the name to `Scheduling` in `models/scenario.py`. To compare it with the market on the same fleets, topology and days, the market experiment can run it beside `MarketScheduler`. Its allocations then appear as new keys in `MarketLevelResult.overload`, and the printed tables and the overload figure pick them up without changes.

**A new measure.** Compute it where its siblings are computed (`fleet/metrics.py`, `network/overload.py` or `scheduling/market.py`). Add a field with a `title` to the matching model (`FleetMetrics`, `ReplicationOverload` or `MarketMetrics`), and add its name to the list beside that model (`FLEET_METRICS`, `OVERLOAD_METRICS` or `MARKET_METRICS`). Its intervals, its place in `metrics.json` and its row in the printed metric tables follow from the list, and the title is its label. A table or figure that shows a chosen few measures, such as the network penetration table, names them itself.

**A new price source.** Implement `PriceSource` (`data/source.py`): one method, `load(day, region) -> PriceSeries`. Any scheduler that takes a `PriceSource` will accept it.

**A new scenario setting.** Add the field to `Scenario`, or a section model in `models/`, and any rule that ties sections together to `Scenario.the_sections_fit_together`. A bad value is then refused when the file loads, with the field's name in the message.

**A new figure.** Add a function in `viz/` that takes a result model and returns a Matplotlib `Figure`, styled with `apply_style` and `style_axes`. Save it from the command with `save_figure`.

**A new command.** Add a module in `commands/` that loads its inputs, calls the library, and returns a result model; a view in `render/`; and a function in `cli.py` that wires the two. `commands/run_home.py` is the smallest example.
