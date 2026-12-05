---
covers:
  - commands/network.py
  - commands/market.py
  - scheduling/market.py
  - models/market.py
  - viz/market.py
  - fleet/generate.py
  - network/topology.py
  - network/flow.py
  - network/overload.py
  - scheduling/independent.py
  - viz/network.py
  - models/network.py
  - models/results.py
  - models/runs.py
  - models/statistics.py
  - prices/config.py
  - prices/dataset.py
  - prices/curves.py
  - prices/targets.py
  - prices/evaluation.py
  - prices/response.py
  - prices/figures.py
  - data/agile_formula.py
  - data/agile_history.py
  - prices/wholesale.py
  - prices/residual_load.py
  - data/gas_price.py
  - data/carbon_price.py
  - prices/fuel_cost.py
---

# Architecture

This page is the detailed reference for the network and market paths and the price-curve pipeline. For the overall picture, start with [How it fits together](pipeline.md).

A run draws a fleet, solves each home on its own, and reads the network off the resulting imports. A home never reads a node. The only signal it can receive from the network is the per-slot price adjustment, which milestone 4 leaves at zero. The limit is measured here and enforced later, through that price.

## Stages

1. **Fleet.** `generate_fleet` draws households and batteries for one replication seed. `with_demand` reloads each home on the civil day being solved.
2. **Topology.** `build_topology` turns the scenario's `[network]` section into a `NetworkSpec`: a root, one node per transformer, and a map from `home_id` to its transformer. Each transformer's limit is sized from ADMD, headroom, power factor, and the nearest standard rating. When clustering is enabled (ρ > 0), battery ownership clusters by transformer.
3. **Assignment.** `assign_transformers` writes `transformer_id` onto each home from that map.
4. **Day.** `solve_fleet` schedules every home. `Network.evaluate` then aggregates imports. Without a spec it reports the root only. With a spec it sums each node from the leaves upward: the homes attached to the node, then each child into its parent. Overload is how far the flow sits above the limit, and a node with no limit stays at zero.
5. **Overload.** `day_overload` computes per-transformer overload metrics for one day: peak utilisation, overload energy, overloaded slot count, and the hidden-overload share. `summarise_replication` reduces those days, and the replication means go through the same t-interval as any other metric.
6. **Report and figures.** The command prints the intervals and saves three figures: the overloaded-share curve against penetration, one transformer's daily flow against its limit, and the peak-utilisation distribution across transformers. `--release` stops before writing outputs when any stub ran.

## Types

| Type | Role |
| --- | --- |
| `NetworkSettings` | The `[network]` section: transformer count, ADMD, headroom, power factor, standard ratings, clustering ρ, and the bounding box |
| `NetworkNode` | `node_id`, `parent_id` (`None` at the root), optional `limit_kw`, optional `Location` |
| `NetworkSpec` | The tree, plus `home_transformer` |
| `NodeFeedback` | One node's flow, limit, and overload for the day |
| `DayOverload` | Per transformer: peak utilisation, overload energy (kWh), overloaded slots; plus the hidden-overload share |
| `ReplicationOverload` | Share of transformers overloaded, mean and worst utilisation, total overload energy, the hour overloads occur most, hidden-overload share |

A scenario with no `[network]` section does not enter this path. It still solves against one unconstrained root.

## Fleet in the loop

A scenario with `scheduling = "market"` makes each home's tariff depend on what the whole fleet charges, through the price curve (`docs/formulation.md`, Fleet in the loop). Its `[market]` section gives the settings, and it needs a `[network]` section too. `experiments/market.py` runs it, through the shared day loop in `experiments/pipeline.py` with `MarketScheduler`; `commands/market.py` writes its files and figures.

### Stages

1. **Fleet and topology.** As in the network path: `build_topology` once, then `generate_fleet` and `assign_transformers` once for each ρ, local penetration and replication. That fleet, on each day, is shared by every price model and national fleet size M, so every M is paired with M = 0 on the same fleets, topology and days. M = 0 is always run, even when the scenario does not list it. `[network] rho` may be a list in a market scenario; the plain network path takes one value.
2. **Price inputs.** `day_price_inputs` in `prices/price_inputs.py` builds a `DayPriceInputs` for each day, once per run and price model (the main model, then each robustness model): residual load R, fuel cost k and wholesale price π per slot, from the price-curve loaders (`invert_rates`, `load_residual_load`, `compute_fuel_cost`) with the fuel-cost settings of `calibration/price_curves.toml`, the historical Agile rates (`HistoricalAgileSource`), and the model's curve for that year. It reads the price-curve cache (`--cache-dir`, default the one the calibration config names). A capped slot is kept as a censored one, as in `build_dataset`. A day in the Energy Price Guarantee, or missing any input in any slot, fails with an error naming the day. `prices(added_load_gw)` is (PRICE): the Agile rate in each slot when the fleet adds b GW, through `price_response`. `out_of_range_slots` counts slots where R + b leaves the curve's range.
3. **Equilibrium.** `solve_market_day` solves the fleet-day as one linear program, (JOINT) subject to (LINK), and returns a `MarketDay`: the added load b*, the prices P(b*), and each home's schedule under two allocations. `build_fleet` builds the program: each battery home's block from `build_home(day, with_mode=False)` in `optimise/home.py`, side by side, plus K segment columns per slot whose slopes σ come from the day's prices at the breakpoints. It reads prices through `DayPricing`, a protocol that `DayPriceInputs` satisfies, so tests can pass a simple price of their own. **Joint** is the LP's own schedule. **Re-planned** is `solve_fleet` at P(b*): each battery home solved alone by `optimise_home`. Homes without a battery are not in the program and import their demand in both. With M = 0 or no battery home it is the historical-price run. It also returns `EquilibriumDiagnostics`.
4. **Network.** `Network.evaluate` runs once per allocation per day, then `day_overload` and `summarise_replication` produce the same overload metrics as a network run, for each allocation.
5. **Metrics and report.** `market_metrics` reduces a replication's days to `MarketMetrics` (`docs/formulation.md`, Market measures). Replications go through `t_interval` into one `MarketLevelResult` per (price model, ρ, M, local penetration), with the paired difference from M = 0 for every market and overload metric. Only the headline point, the first ρ and the highest local penetration, is repeated under the robustness models. Diagnostics keep their worst value per point and over the run, and every fleet-day's diagnostics are logged to `diagnostics.json`. The command writes `frames.json` (joint allocation, first replication, headline point, largest M), `metadata.json`, `diagnostics.json` and `metrics.json`, which holds the `MarketSweep` with the solve count and wall time. `--release` stops before writing when any stub ran.
6. **Figures.** `viz/market.py` reads `metrics.json` back (`read_market_sweep`) and draws three figures, each as SVG and PNG: `added_load`, the net power per battery home over the day (GW per million batteries) at M = 0 and each M at the headline point; `saving_by_model`, saving per battery home against M with intervals, one line per price model; `overload_by_penetration`, share of transformers overloaded against local penetration, one line per M, one panel per allocation and ρ.

### Types

| Type | Role |
| --- | --- |
| `MarketSettings` | The `[market]` section: M (one value or a list), price model name, robustness models and parameters file, segments K, equilibrium tolerance (pence per home per day), the curve's range of R + b |
| `DayPriceInputs` | One UK day in one region: R, k, π (with censoring bounds) per slot, the historical rates, the curve h and its target, `prices(b) -> PriceSeries` and `out_of_range_slots(b, range)`. Any `FittedCurve` can be passed, so tests can use a simple one |
| `MarketDay` | b* per slot (GW), P(b*) and P(0), which homes have a battery, every home's schedule under the joint and re-planned allocations, and the diagnostics |
| `DayPricing` | Protocol: `prices(b) -> PriceSeries` and `out_of_range_slots(b, range)`, what the equilibrium needs from a day's price inputs |
| `HomeProblem` | One home's columns, bounds and constraints from `build_home`, with no objective; `schedule(x, prices)` reads a schedule back |
| `FleetProblem` | (JOINT) subject to (LINK) from `build_fleet`: the homes' blocks, the segment slopes σ and breakpoints, ready for `milp` |
| `EquilibriumDiagnostics` | Linearisation error (p/kWh), (MODE) breaks, largest and total re-plan saving (pence) and whether the largest exceeds the tolerance, how far the re-planned allocation's national load is from b* (GW), slots with R + b outside the curve's range |
| `MarketMetrics` | Per replication: peak added load and its hour, saving per battery home, price change without a battery, mean charging and discharging price, and the net power per battery home in each slot |
| `MarketLevelResult` | One (price model, ρ, M, penetration) point: market metrics and both allocations' overload metrics as intervals, each with its paired difference from M = 0, the mean net power per battery home per slot, and the worst diagnostics |
| `MarketSweep` | What `metrics.json` stores under `market`: the price models, the headline point, solve count, wall time, the worst diagnostics over the run, and every `MarketLevelResult` |
| `DiagnosticsRecord` | One fleet-day's `EquilibriumDiagnostics` with its point, replication and day, as `diagnostics.json` logs it |

## Price curves

A separate pipeline calibrates price curves: the relationship between wholesale electricity price and residual load (demand minus renewables). The curve tells the fleet simulator how scheduling decisions that shift aggregate demand change the price. It runs from `scripts/fit_price_curves.py`, not through the `fleet-sim` CLI.

### Stages

1. **Load.** Three data loaders in `fleet_sim/data/` provide wholesale prices (inverted from Agile), residual load, and marginal fuel cost. `build_dataset` in `prices/dataset.py` joins them on settlement period into `PriceObservation` records. It drops slots missing any input, and records per year how many each rule dropped. A slot whose Agile rate is capped is kept as a censored observation: its π is a lower bound, with an upper bound where one is known (the Q4 2022 EPG floor). `summarise` gives rows, censored rows, and the mean and range of π (exact slots only), R and k per year. Censored slots stay in: fitting uses their bounds, and evaluation leaves them out of every error.
2. **Split.** Splits are by whole year, because neighbouring half-hours are near-duplicates. `selection_folds` makes the leave-one-year-out folds for model selection, over the training years only. `final_test_split` is the only function that returns final-test rows; `compare` never calls it.
3. **Transform.** A `Target` extracts the dependent variable from each observation. Raw targets use the wholesale price directly; the fuel-adjusted target divides it by fuel cost. A target also says whether to fit per year or pool all years.
4. **Fit.** A `PriceCurve` fits residual load and bounds on `y` and returns a `FittedCurve` with `predict` and `slope` methods. No family knows about targets.
5. **Evaluate.** `evaluate` scores a fitted curve on one year, producing a `FitResult`: RMSE overall, by season and by hour, the slope error between consecutive half-hours, and that slope error weighted by where a fleet charges and discharges. The weights come from `fleet_charging` in `prices/fleet_weights.py`, which runs the `[evaluation]` scenario over the training years at the Agile prices of those days (`HistoricalAgileSource`) and caches the run. Pooled targets are scored on each held-out year. Per-year targets are fitted to each year and scored on the same year, since a one-year curve has no other year to predict.
6. **Compare / Finalise** (`prices/calibration.py`; the script loads the data and the fleet's charging, then calls it). `compare` runs all (family, target) models and writes `evaluation.json`, the Markdown table from `comparison_table`, figures, and residuals for the models named on the command line. `finalise` refits the `[chosen]` main and robustness models on training data, evaluates them on the final-test year, and writes `calibration/price_curves.json` — but only after `require_no_stubs()` confirms no stub ran, and only if that file does not exist yet, so the final-test year is read once. Later milestones read a model back with `load_price_model`.

A model is a (curve family, target) pair. The family does not know about targets, and no target knows about families.

### Types

| Type | Role |
| --- | --- |
| `PriceObservation` | One half-hour: timestamp, wholesale price (£/MWh), whether it is censored and its upper bound if known, residual load (GW), fuel cost (£/MWh), year |
| `PriceDataset` | Aligned observations, with the per-year drop and censored counts (`YearDrops`) that produced them |
| `SplitSpec` | `[splits]` config: training years and the final-test year, which must come after them |
| `Fold` | One leave-one-year-out split: held-out year, train and test datasets |
| `YearSummary` | Rows, censored rows, and the mean and range of π (exact slots only), R and k for one year |
| `FittedCurve` | Protocol: `predict(r_gw)` and `slope(r_gw)` |
| `PriceCurve` | Protocol: `fit(r_gw, y_lower, y_upper) -> FittedCurve` |
| `Target` | Protocol: `to_target(obs) -> y`, `to_price(y, obs) -> price`, `per_year` flag |
| `FitResult` | Metrics for one model on one year |
| `FleetCharging` | A fleet's net battery power in each slot, for weighting slope errors |
| `EvaluationReport` | Comparison of all fitted models |
| `CalibrationConfig` | Validates `calibration/price_curves.toml` |
