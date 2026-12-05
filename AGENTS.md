# AGENTS.md

Instructions for AI coding agents (Cursor, Claude Code) working in this repository. Human contributors should read CONTRIBUTING.md; this file is the same conventions written for an agent.

## What this project is

A simulator of UK home batteries scheduled against half-hourly electricity prices (Octopus Agile), scaling from one home to a fleet, to study how fleets of individually optimal batteries create new demand peaks and how coordination strategies trade savings against peak reduction.

The maths is specified in `docs/formulation.md`. Code implements that document; if they disagree, stop and say so rather than picking one.

## How work is done

- Every change belongs to one GitHub issue. Work only on what that issue's acceptance criteria describe. Do not touch files outside its scope; if something else needs changing, say so in your summary instead of changing it.
- Keep each change small enough for a human to review in one sitting. If an issue looks too large, propose a split before writing code.
- Ask before adding any dependency.
- Finish with a short summary: what changed, why, and each decision the issue didn't settle, with the reason for it.

## How a milestone is built

- **Make the change easy first.** If new work would copy existing orchestration, the first issue is a refactor that changes no behaviour. Prove it by reproducing the committed results exactly.
- **Start each new idea from a case small enough to solve by hand.** That case is the first test, written before the implementation, so the first output is a number someone has already checked.
- **Widen in thin, real slices.** Go from one fleet-day to a scenario, then the sweep, then metrics and figures, then the write-up. Every slice produces real results; review what got wider, not what replaced a placeholder.
- **When the design is uncertain, spike first.** A short throwaway script under `scripts/` explores the idea on the tiny case. The library version follows as a normal issue with tests.

## Issues

- Read the issue you're working on with `gh issue view <number>` before planning.
- Treat its acceptance criteria as the definition of done, and its "Out of scope" section as a hard limit.
- If a change has no issue, draft one in the same shape as the existing issues (scope, acceptance criteria, out of scope) and create it once the user has agreed to the text.
- Don't edit, comment on or close issues. Issues close when the PR that says "Closes #<number>" merges.

## Stubs

The codebase may contain stubs: functions that return placeholder data while the real implementation is pending. Use one only for a stage that genuinely can't be built yet, not as a default first step. Placeholder output must never be mistaken for a result.

- Every stub is registered with the `@stub("reason")` decorator. Any function returning placeholder data is a stub, however small.
- A stub takes and returns the real types for its stage (e.g. `Fleet`, `PowerProfile`, `NodeFeedback`). Don't change an interface just to make a stub easier.
- Never write unmarked placeholder logic: no hard-coded "realistic-looking" numbers, no simplified versions presented as real. If you can't implement something fully within the issue's scope, leave a marked stub and say so in your summary.
- When you replace a stub, remove its decorator in the same PR and add tests that would fail against the stub.
- Outputs produced while any stub is active must say so (`STUB` prefixes, figure watermarks), and `--release` runs fail. Don't remove or weaken these markers.

## Codebase map

```
src/fleet_sim/       Each package's __init__.py says its job. Listed bottom-up; each
                     uses only those above it (prices/ calibration is the exception).
  models/            Pydantic types shared by every package (Scenario, Schedule,
                     ScheduledDay, results, ...). extra="forbid", frozen=True, units in
                     names. Bounded field types, SLOTS_PER_DAY and HOURS_PER_SLOT
                     in constraints.py. Intervals in statistics.py; what each
                     experiment returns in results.py; what each command
                     returns and writes to metrics.json in runs.py.
  data/              Fetch and cache external data only. PriceSource protocol
                     (source.py); the fetch, cache write and cache places every
                     loader shares (fetch.py); Agile prices, household demand,
                     national series.
  optimise/          One home's LP/MILP (home.py) and the rule baseline (rule.py).
  network/           Transformer trees (topology.py), flow (flow.py), overload.
  fleet/             Drawing a fleet (generate.py), measuring a fleet-day (metrics.py),
                     frames for the viewer (frames.py).
  prices/            Price curves: calibration (calibration.py, run by
                     scripts/fit_price_curves.py) and the price response the
                     market uses (price_inputs.py).
  scheduling/        Scheduler protocol (scheduler.py); each home alone
                     (independent.py); the market equilibrium (market.py).
  experiments/       The shared day loop (pipeline.py) and the experiments on it:
                     report.py, sweep.py, network.py, market.py, date_range.py.
                     Scenario loading in scenario.py.
  commands/          One module per CLI command: load, run, write files and figures.
                     run_scenario.py dispatches to plain.py, network.py, market.py.
  render/            Rich console output for each command.
  viz/               Matplotlib figures; apply_style/style_axes, save_figure.
  cli.py             Typer app. Wires commands, turns user errors into exit code 1.
  config_file.py     load_toml_model(): any TOML config into its Pydantic model.
  progress.py        RunProgress protocol and NO_PROGRESS.
  random_streams.py  Named, independent NumPy generators from one master seed.
  stubs.py           @stub("reason") decorator. Tracks which stubs ran per invocation.
```

## Canonical examples

When exploring how the codebase does something, start with these files rather than reading broadly:

- **Pydantic model**: `models/home.py` — constrained field types, a cross-field validator, unit-named fields, frozen config
- **Protocol**: `data/source.py` (`PriceSource`) — structural subtyping, no base class
- **Scheduler**: `scheduling/scheduler.py` (`Scheduler`), implemented by `scheduling/independent.py`; a new way to schedule is a new class there
- **Day loop**: `experiments/pipeline.py` (`simulate_days`); experiments call it rather than writing their own loop
- **TOML loading**: `config_file.py` (`load_toml_model`), called by `experiments/scenario.py`'s `load_scenario`
- **CLI command**: `commands/run_home.py` → wired in `cli.py`
- **Test with fixtures**: `tests/test_agile.py` — fixture files, opener injection, no network
- **Stub tracking**: `commands/network.py` — `begin_stub_run`, `active_stubs`, `require_no_stubs`
- **Overview for people**: `docs/pipeline.md` — how the parts fit and where each extension goes
- **Figures**: `viz/network.py` — `apply_style`, `style_axes`, `save_figure`

## Code conventions

- Python 3.12, `src/` layout, managed with `uv`.
- Data crossing a module boundary goes through a Pydantic model (e.g. `BatterySpec`, `PriceSeries`, `Schedule`). Do not pass raw dicts or bare arrays between modules.
- `load_` gets an input: external data through its cache, or a file a person writes (a scenario, a config). `read_` reads back a file a run wrote (frames, metrics, an evaluation).
- Units go in names: `capacity_kwh`, `max_charge_kw`, `price_p_per_kwh`. A slot is 30 minutes, so energy per slot is `power_kw * 0.5`.
- Fractions, not percentages: state of charge and efficiencies are in [0, 1]. Validate this.
- Any function implementing an equation states that equation in its docstring and references the section of `docs/formulation.md`.
- Type everything, tests included; `uv run mypy` (strict, over src and tests) must pass. `ruff check` and `ruff format` must pass.
- Prefer clear code over clever code. No metaprogramming, no premature abstraction.

## Tests

Tests exist to catch a wrong answer, not to restate the code. Prefer fewer, stronger tests.

What to test:

- Every behaviour change comes with tests in `tests/`: one per acceptance criterion, through the public function. Don't test `_private` helpers directly.
- Every equation gets one case small enough to solve by hand, with the working in a comment. One worked case is one test with several asserts; don't split it into a test per field.
- Several inputs to the same rule (rate tables, boundaries, invalid values) go in one `@pytest.mark.parametrize` table, not one test each.
- A replaced stub needs at least one test that fails against the stub, not more because of it.

What not to test:

- What Pydantic, mypy or the library already guarantee: field types, `extra="forbid"`, that a valid model constructs, `isinstance` on return values. Do test custom validators and their messages.
- A shared mechanism (cache read/write, opener injection, clock-change rejection) more than once. Test it where it's implemented, plus one end-to-end CLI test.
- The same behaviour at several layers. Test the lowest layer that owns it.

Mechanics:

- Tests never touch the network. Use the fixture files in `tests/fixtures/`; put repeated setup in a fixture or `conftest.py` instead of copying it.
- Random behaviour takes an explicit seed.
- If a module's tests are longer than the module itself, say why in your summary.

## Do not

- Do not commit downloaded data; it is cached outside the repo (see `.gitignore`). Derived calibration files under `calibration/` (e.g. `price_curves.json`) are committed.
- Do not set arguments explicitly when the library default is correct.
- Do not silence type or lint errors with ignores unless the issue says to.
