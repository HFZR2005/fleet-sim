---
covers:
  - optimise/home.py
  - models/home.py
  - models/scenario.py
  - network/flow.py
  - network/overload.py
  - prices/curves.py
  - prices/targets.py
---

# One-home problem

This note specifies the optimisation problem for a single home battery over one day. The battery chooses when to charge and discharge so as to minimise the cost of electricity imported from the grid. Demand and the import price are known parameters. Later optimiser code implements the equations in this file.

Export payments, on-site solar, degradation, and forecasts are out of this problem. They are named under [Later extensions](#later-extensions).

## Notation

The import tariff is $`p_t`$. Usable storage at a full battery is $`E`$, in kWh. $`\lambda`$ is reserved for Lagrange multipliers in later milestones, when a coordinator prices a shared constraint. It is not a price in this note.

## Time grid

A day is $`T = 48`$ slots, indexed $`t = 0, \ldots, T - 1`$. Each slot lasts

$$
\Delta = 0.5 \text{ hours}.
\tag{DT}
$$

Energy in kWh over a slot is power in kW times $`\Delta`$. In code that factor is `0.5`. The worked example below uses the same slot length with a shorter horizon, $`T = 2`$, so the same equations can be checked by hand.

British Summer Time changes the length of two civil days. The spring change has 46 half-hour slots and the autumn change has 50. This problem is a 48-slot day on a day that lasts 24 hours. The Agile import price loader rejects the 46- and 50-slot dates with an error and does not return a shorter or longer series.

## Parameters

| Code name | Symbol | Domain | Unit |
| --- | --- | --- | --- |
| `capacity_kwh` | $`E`$ | $`> 0`$ | kWh of stored energy at state of charge 1 |
| `max_charge_kw` | $`\bar{c}`$ | $`\geq 0`$ | kW |
| `max_discharge_kw` | $`\bar{d}`$ | $`\geq 0`$ | kW |
| `eta_charge` | $`\eta^{c}`$ | $`(0, 1]`$ | fraction stored per unit of AC energy drawn to charge |
| `eta_discharge` | $`\eta^{d}`$ | $`(0, 1]`$ | fraction delivered as AC energy per unit taken from the store |
| `soc_initial` | $`s_0`$ | $`[0, 1]`$ | state of charge at the start of slot 0 |
| `demand_kw[t]` | $`L_t`$ | $`\geq 0`$ | kW, average house load in slot $`t`$ |
| `price_p_per_kwh[t]` | $`p_t`$ | real | pence per kWh imported in slot $`t`$ |
| `price_adjustment_p_per_kwh[t]` | $`a_t`$ | real, default 0 | pence per kWh added to the tariff in the objective |

State of charge is a fraction in $`[0, 1]`$. Both efficiencies are fractions in $`(0, 1]`$. Zero is rejected for either efficiency: the state-of-charge update divides by discharge efficiency. A number such as 90 is rejected as well: 90% is written 0.9.

`demand_kw` is average power in kW over the slot, the same unit as charge and discharge. The house's energy in that slot is `demand_kw * 0.5` kWh. One kilowatt for the half hour is half a kilowatt-hour. A day carries 48 `demand_kw` values and 48 `price_p_per_kwh` values. `price_adjustment_p_per_kwh` has one value per slot when it is passed in. Omitted, every $`a_t`$ is zero.

A price may be negative: the import tariff then pays the household for each imported kWh.

## Decision variables

For each slot $`t = 0, \ldots, T - 1`$:

| Code name | Symbol | Unit | Meaning |
| --- | --- | --- | --- |
| `charge_kw[t]` | $`c_t`$ | kW | AC power drawn from the house bus into the battery |
| `discharge_kw[t]` | $`d_t`$ | kW | AC power delivered from the battery onto the house bus |
| `grid_import_kw[t]` | $`g_t`$ | kW | AC power imported from the grid |
| `soc[t]` | $`s_{t+1}`$ | fraction | state of charge at the end of slot $`t`$ |
| `charge_mode[t]` | $`y_t`$ | $`\{0, 1\}`$ | which power-flow direction the slot allows |

`charge_kw`, `discharge_kw`, `grid_import_kw`, and `demand_kw` are all average AC power on the house bus. The mode variable is the device that stops a slot charging and discharging at once; it is defined in [Simultaneous charge and discharge](#simultaneous-charge-and-discharge). The other four are the physical schedule.

`soc_initial` is $`s_0`$, the state of charge before slot 0. It is a parameter. `soc[t]` stores $`s_{t+1}`$, the state of charge after slot $`t`$ has elapsed. The end of the day is `soc[T - 1]`, which is $`s_T`$.

## Constraints

### State of charge

$$
s_{t+1}
  = s_t
  + \frac{\Delta}{E}
    \left(
      \eta^{c}\, c_t
      - \frac{d_t}{\eta^{d}}
    \right),
  \qquad t = 0, \ldots, T - 1.
\tag{SOC}
$$

Charging power $`c_t`$ draws $`c_t \Delta`$ kWh from the bus and stores the fraction $`\eta^{c}`$. Discharge power $`d_t`$ delivers $`d_t \Delta`$ kWh to the bus and removes $`d_t \Delta / \eta^{d}`$ kWh from the store. In code, with `soc_prev = soc_initial` when `t == 0` and `soc_prev = soc[t - 1]` otherwise:

```text
soc[t] = soc_prev
    + (
        eta_charge * charge_kw[t] * 0.5
        - discharge_kw[t] * 0.5 / eta_discharge
      ) / capacity_kwh
```

### Bounds

$$
0 \leq s_t \leq 1,
  \qquad t = 1, \ldots, T.
\tag{SOC-BOUNDS}
$$

$$
0 \leq c_t \leq \bar{c},
  \qquad
0 \leq d_t \leq \bar{d},
  \qquad
g_t \geq 0.
\tag{POWER-BOUNDS}
$$

$`g_t \geq 0`$ is the no-export rule: the house does not send power to the grid. The upper bounds on $`c_t`$ and $`d_t`$ are the inverter limits. [Simultaneous charge and discharge](#simultaneous-charge-and-discharge) tightens those upper bounds with $`y_t`$.

### Energy balance

The bus balances in every slot. House load and battery charging are supplied by grid import and battery discharge:

$$
g_t + d_t = L_t + c_t,
  \qquad t = 0, \ldots, T - 1.
\tag{BALANCE}
$$

Given $`c_t`$, $`d_t`$, and $`L_t`$, this equality fixes $`g_t`$. The import stays a decision variable so the no-export bound and the objective are written on it directly.

### End of day

$$
s_T = s_0.
\tag{TERMINAL}
$$

In code, `soc[T - 1] == soc_initial`.

The objective prices grid imports during the day and does not price energy that is already in the battery at $`s_0`$. With no condition on $`s_T`$, that stored energy is free. Whenever import prices are positive, discharging it cuts the bill and nothing charges the household for the energy taken out of the store, so the minimiser empties the battery. Equality with the starting state of charge closes that. Every kWh taken out has to be put back before the day ends, and a lower bill then comes from moving energy between prices.

The same equality covers a day that contains negative prices. A free ending state of charge would let the schedule finish full of energy the tariff paid the household to absorb, and the next day would inherit that store. Finishing where the day started means every kWh kept was paid for inside the day.

## Objective

Minimise the adjusted import cost in pence:

$$
\sum_{t=0}^{T-1} (p_t + a_t) \, g_t \, \Delta.
\tag{COST}
$$

$`g_t \Delta`$ is imported energy in kWh. $`p_t`$ is the import tariff and $`a_t`$ is the price adjustment, both in pence per kWh. $`a_t`$ is how a later coordinator, and through it a network limit, will reach this home: the home keeps solving the same problem, and the only new input is that per-slot price. It is zero unless that coordinator sets it.

The solver minimises (COST). The schedule's `cost_pence` is the household's tariff bill and leaves the adjustment out:

$$
\sum_{t=0}^{T-1} p_t \, g_t \, \Delta.
$$

In code that bill is `price_p_per_kwh[t] * grid_import_kw[t] * 0.5`. When every $`a_t`$ is zero, the bill and (COST) are the same number. The worked example is that case.

## Simultaneous charge and discharge

(SOC), (BALANCE), and (POWER-BOUNDS) are linear, and they allow $`c_t > 0`$ and $`d_t > 0`$ in the same slot. That pair is not a useful inverter schedule. It is an artefact of treating the two powers as independent.

Hold the stored energy fixed across the slot by setting

$$
d_t = \eta^{c} \eta^{d}\, c_t.
$$

(BALANCE) then gives an import strictly above the load whenever the round trip loses energy:

$$
g_t
  = L_t + c_t \bigl(1 - \eta^{c} \eta^{d}\bigr).
$$

The extra import is the energy turned into heat. If $`p_t > 0`$, that heat is bought at a positive price, so it cannot help the bill. If $`p_t < 0`$, the tariff pays for it. Cycling both powers, and holding the state of charge still, can then be optimal. It remains available when the battery is full, where a pure charge would break the state-of-charge cap, and when the terminal condition forbids a net gain over the day. The linear program takes that payment. A home inverter carries power in one direction at a time, so the payment is not a real option.

The solve drops (MODE) first. That linear program is priced at the effective price $`p_t + a_t`$, not at the tariff alone. If any slot comes back with both powers positive, past a small tolerance, the home is solved again with (MODE) and that is the schedule that is kept. Both powers are profitable only when $`p_t + a_t`$ is negative, so a positive tariff does not by itself mean the linear program is safe: a negative adjustment can still pay for the loss, and a positive adjustment can stop a negative tariff from paying for it. The schedule records which of the two solves produced it.

The formulation shuts the artefact off with one binary per slot:

$$
c_t \leq \bar{c}\, y_t,
  \qquad
d_t \leq \bar{d}\, (1 - y_t),
  \qquad
y_t \in \{0, 1\}.
\tag{MODE}
$$

$`y_t = 1`$ allows charging and forces `discharge_kw[t] = 0`. $`y_t = 0`$ allows discharging and forces `charge_kw[t] = 0`. Both powers may be zero in either mode, so an idle slot does not have a unique `charge_mode`. With (MODE) the program is a mixed-integer linear program. Dropping $`y_t`$ brings back the linear program that can earn money by cycling on a negative price.

Illustration, separate from the test case. One slot, $`T = 1`$, $`L_0 = 0`$, $`p_0 = -8`$, $`E = 2`$, $`\eta^{c} = \eta^{d} = 0.5`$, $`\bar{c} = \bar{d} = 4`$, and (TERMINAL) in force. (SOC) with $`s_1 = s_0`$ gives $`c_0 = 4 d_0`$. Import is $`g_0 = 3 d_0`$. The charge limit binds at $`d_0 = 1`$, $`c_0 = 4`$, hence $`g_0 = 3`$ kW and $`1.5`$ kWh imported. Because the price is negative, that point is the linear program's optimum. (COST) is $`-8 \times 1.5 = -12`$ pence, twelve pence earned for dissipating a loss. (MODE) forbids that point. The only feasible schedule is $`c_0 = d_0 = g_0 = 0`$, with bill 0.

## Worked example

This is the instance to reuse as a test. Horizon $`T = 2`$, slot length (DT). Every price adjustment is zero, so (COST) is the tariff bill. The mode constraints are satisfied, and the schedule below is also the unique minimiser of (COST) subject only to (SOC), (SOC-BOUNDS), (POWER-BOUNDS), (BALANCE), and (TERMINAL).

| Parameter | Value |
| --- | --- |
| `capacity_kwh` | 2 |
| `max_charge_kw` | 8 |
| `max_discharge_kw` | 2 |
| `eta_charge` | 0.5 |
| `eta_discharge` | 0.5 |
| `soc_initial` | 0.25 |
| `demand_kw` | `[1, 1]` |
| `price_p_per_kwh` | `[2, 10]` |

Substitute $`\Delta`$, $`E`$, and the efficiencies into (SOC):

$$
s_{t+1} = s_t + 0.125\, c_t - 0.5\, d_t.
$$

(TERMINAL) says $`s_2 = s_0`$, so the two steps sum to zero:

$$
c_0 + c_1 = 4 (d_0 + d_1).
\tag{EX-CYCLE}
$$

(BALANCE) with $`L_t = 1`$ gives $`g_0 = 1 + c_0 - d_0`$ and $`g_1 = 1 + c_1 - d_1`$. (COST) in pence is

$$
2 \cdot g_0 \cdot 0.5 + 10 \cdot g_1 \cdot 0.5
  = g_0 + 5 g_1
  = 6 + c_0 - d_0 + 5 c_1 - 5 d_1.
$$

Replace $`c_0`$ using (EX-CYCLE):

$$
\text{bill}
  = 6 + 3 d_0 - d_1 + 4 c_1,
  \qquad
\text{bill} - 5
  = 1 + 3 d_0 - d_1 + 4 c_1.
$$

$`g_1 \geq 0`$ says $`d_1 \leq 1 + c_1`$, so $`-d_1 \geq -1 - c_1`$. Therefore

$$
\text{bill} - 5
  \geq 1 + 3 d_0 - 1 - c_1 + 4 c_1
  = 3 d_0 + 3 c_1
  \geq 0,
$$

because $`d_0 \geq 0`$ and $`c_1 \geq 0`$. The bill is at least 5 pence. Equality needs $`d_0 = 0`$, $`c_1 = 0`$, and $`d_1 = 1 + c_1`$, hence $`d_1 = 1`$. (EX-CYCLE) then gives $`c_0 = 4`$.

That point is inside the remaining bounds: $`c_0 = 4 \leq 8`$, $`d_1 = 1 \leq 2`$, $`g_0 = 5 \geq 0`$, $`g_1 = 0`$, and the states of charge from (SOC) are $`s_1 = 0.75`$ and $`s_2 = 0.25`$. Both lie in $`[0, 1]`$. No other feasible point reaches 5 pence, so the schedule is unique:

| $`t`$ | `charge_kw` | `discharge_kw` | `grid_import_kw` | `soc` at end of slot | `charge_mode` |
| --- | --- | --- | --- | --- | --- |
| 0 | 4 | 0 | 5 | 0.75 | 1 |
| 1 | 0 | 1 | 0 | 0.25 | 0 |

The bill is 5 pence. Slot 0 imports $`2.5`$ kWh at 2 p/kWh. Slot 1 imports nothing: the battery covers the 1 kW load, and $`s_2`$ is back at $`0.25`$.

Without the battery, $`g_t = L_t`$ and the bill is $`0.5 \times 2 + 0.5 \times 10 = 6`$ pence. The battery saves 1 pence by buying the evening load in the cheap slot, including the energy the round trip loses.

## Realistic worked example

Same horizon and slot length, with efficiencies and power limits in the range of a home battery. The inverter limits do not bind: the house load and the round-trip loss do. Every adjustment is zero.

| Parameter | Value |
| --- | --- |
| `capacity_kwh` | 10 |
| `max_charge_kw` | 5 |
| `max_discharge_kw` | 5 |
| `eta_charge` | 0.95 |
| `eta_discharge` | 0.95 |
| `soc_initial` | 0.5 |
| `demand_kw` | `[1, 1]` |
| `price_p_per_kwh` | `[10, 20]` |

$`\Delta / E = 0.05`$. Substituting the efficiencies,

$$
s_{t+1} = s_t + 0.0475\, c_t - \frac{d_t}{19}.
$$

(TERMINAL) forces $`d_0 + d_1 = 0.9025\,(c_0 + c_1)`$, and $`0.9025 = 0.95^2`$ is the fraction of charged energy that comes back as discharge. (BALANCE) with $`L_t = 1`$ is $`g_t = 1 + c_t - d_t`$. (COST) in pence is

$$
5 g_0 + 10 g_1 = 15 + 5 c_0 - 5 d_0 + 10 c_1 - 10 d_1.
$$

Replace $`d_0`$ using (TERMINAL):

$$
\text{bill} = 15 + \frac{39}{80} c_0 + \frac{439}{80} c_1 - 5 d_1.
$$

The coefficient of $`d_1`$ is negative, so a minimum takes $`d_1`$ as large as the bounds allow. $`g_1 \geq 0`$ says $`d_1 \leq 1 + c_1`$, $`d_0 \geq 0`$ says $`d_1 \leq 0.9025\,(c_0 + c_1)`$, and the inverter says $`d_1 \leq 5`$. On the face $`d_1 = 1 + c_1`$, which needs $`c_0 \geq 400/361 + (39/361)\, c_1`$,

$$
\text{bill} = 10 + \frac{39}{80}(c_0 + c_1).
$$

That expression falls as $`c_0 + c_1`$ falls, and the smallest sum on the face is $`c_1 = 0`$, $`c_0 = 400/361`$. Then $`d_0 = 0`$, $`d_1 = 1`$, $`g_0 = 761/361`$, $`g_1 = 0`$. The bill is $`3805/361`$ pence, about 10.540. Charge is about 1.108 kW and discharge is 1 kW, both under the 5 kW limits. The states of charge are $`s_1 = 1/2 + 19/361`$ and $`s_2 = 1/2`$.

On the other face, $`d_0 = 0`$, the bill is $`15 - 4.025\, c_0 + 0.975\, c_1`$, which is higher for every smaller $`c_0`$. Setting $`d_1`$ to the inverter limit forces a large $`c_1`$ and a higher bill. The schedule is unique:

| $`t`$ | `charge_kw` | `discharge_kw` | `grid_import_kw` | `soc` at end of slot | `charge_mode` |
| --- | --- | --- | --- | --- | --- |
| 0 | $`400/361`$ | 0 | $`761/361`$ | $`1/2 + 19/361`$ | 1 |
| 1 | 0 | 1 | 0 | $`1/2`$ | 0 |

Without the battery the bill is $`0.5 \times 10 + 0.5 \times 20 = 15`$ pence. The battery saves about 4.460 pence. The round trip returns 90.25% of the energy it took from the cheap slot, and $`10 < 0.9025 \times 20`$, so moving the second slot's load into the first slot still pays.

## Fleet measures

These describe a fleet of homes that have each already solved the one-home problem. They are not constraints on that problem.

The root-node flow $`F_t`$ is the sum of the homes' grid imports in slot $`t`$. Peak demand is the greatest $`F_t`$, and the peak slot is the earliest $`t`$ that attains it. The without-battery peak is the same measure on the sum of the homes' demand, the import there would have been with no batteries.

The peak-to-average ratio is the peak divided by the mean of $`F_t`$ over the day. When that mean is zero the ratio is zero.

The coincidence factor is the fleet peak divided by the sum of the homes' own peaks. Each home's peak is the greatest import in its own schedule. When every one of those peaks is zero, the factor is zero. Identical homes that charge in the same slot have a factor of 1: the fleet peak is just the peaks stacked.

Savings are in pence. A home's saving is its no-battery bill minus its tariff bill. The fleet's total saving is the sum of those, and the saving per home is the total divided by the number of homes. The tariff bill leaves any price adjustment out, as in (COST).

## Network

The homes sit on a tree. One node is the root. Every other node has one parent. Each home is attached to exactly one node, and that node is not the root.

Flow at a node is the sum of the grid imports of the homes attached to that node and the flow of each of its children. The sum is taken from the leaves upward, so a parent is added only after its children. The root flow $`F_t`$ is that sum over every home, the same root flow as in [Fleet measures](#fleet-measures).

A node may have a limit, a fixed kW cap, the same in every slot. The limit says the flow is at most that cap. Overload in a slot is how far the flow sits above the cap, and it is zero when the flow is under the cap or the node has no limit.

In this milestone the limit is measured, not enforced. A home still optimises against the tariff, with every price adjustment left at zero. Milestone 5 enforces the limit through those price adjustments.

## Overload metrics

These summarise how far the network is stressed. They are computed after every home has solved and the network flow is known.

### Per transformer per day

Let $`f_t^n`$ be the flow at transformer $`n`$ in slot $`t`$, and $`\bar{f}^n`$ its limit.

**Peak utilisation** is the ratio of peak flow to the limit:

$$
u^n = \frac{\max_t f_t^n}{\bar{f}^n}.
$$

A utilisation above 1 means the transformer is overloaded in at least one slot. A utilisation below 1 means the flow never exceeds the limit.

**Overload energy** is the energy above the limit over the day, in kWh:

$$
E^n = \sum_{t=0}^{T-1} \max(0,\; f_t^n - \bar{f}^n) \, \Delta.
$$

**Overloaded slots** is the count of slots where $`f_t^n > \bar{f}^n`$.

### Hidden overloads

A hidden overload is a slot where the fleet total flow is within the sum of all transformer limits, but at least one transformer is over its own limit. The hidden-overload share is the fraction of slots where this happens:

$$
h = \frac{1}{T} \sum_{t=0}^{T-1} \mathbf{1}\!\left[\sum_n f_t^n \leq \sum_n \bar{f}^n \;\text{and}\; \exists\, n : f_t^n > \bar{f}^n\right].
$$

This is the number that shows why fleet totals alone mislead: the aggregate can look fine while individual transformers are overloaded.

### Per replication

Over one or more days, the replication summary aggregates the per-transformer per-day metrics.

**Share of transformers overloaded** is the fraction of transformers that have at least one overloaded slot across all days in the replication.

**Mean peak utilisation** is the mean of $`u^n`$ across all transformer-day pairs.

**Worst peak utilisation** is the maximum $`u^n`$ across all transformer-day pairs.

**Total overload energy** is the sum of $`E^n`$ across all transformer-day pairs, in kWh.

**Overload hour** is the hour of day (0–23) in which overloaded slots occur most. Each slot $`t`$ maps to hour $`\lfloor t / 2 \rfloor`$. The hour with the highest count of overloaded transformer-slots across all days wins. Ties go to the earliest hour. It is absent when no slot is overloaded.

**Hidden-overload share** is the mean of the per-day hidden-overload shares.

### Overload crossing

At a sequence of penetration levels $`p_1 < p_2 < \ldots < p_K`$, the **overload crossing** for one replication is the smallest $`p_k`$ where the share of transformers overloaded is above zero. It is absent when no level overloads. Over $`R`$ replications, the crossing range is the minimum and maximum of the per-replication crossings, and the **interval-based crossing** is the first $`p_k`$ whose 95% t-interval for the overloaded share lies entirely above zero.

## Price curves

A price curve says how the wholesale price moves with residual load. It is fitted to history and is not part of the one-home problem.

### Model

In half-hour $`i`$ the wholesale price is $`\pi_i`$ (£/MWh), the residual load is $`R_i`$ (GW), and the marginal fuel cost is $`k_i`$ (£/MWh). The model is

```math
\pi_i = k_i\, h(R_i) + \varepsilon_i,
```

where $`h`$ is a curve from one of the families below and $`\varepsilon_i`$ is noise. A target turns each observation into the value $`y_i`$ that $`h`$ is fitted to:

- **Raw:** $`y_i = \pi_i`$. This is the model with $`k_i = 1`$, and $`h`$ is in £/MWh.
- **Fuel-adjusted:** $`y_i = \pi_i / k_i`$, which needs $`k_i > 0`$. $`h`$ is then dimensionless.

The price is recovered as $`\pi = k\, h(R)`$, with $`k = 1`$ for the raw target.

Some slots are censored: the retail rate was capped, so $`\pi_i`$ is known only to lie in $`[\pi_i^-, \pi_i^+]`$, with $`\pi_i^+ = \infty`$ when only a lower bound is known. Both targets are increasing in $`\pi`$ (the fuel-adjusted one because $`k_i > 0`$), so they map these to bounds $`[l_i, u_i]`$ on $`y_i`$. For the fuel-adjusted target, $`[l_i, u_i] = [\pi_i^- / k_i,\ \pi_i^+ / k_i]`$. An exact slot has $`l_i = u_i = y_i`$.

### Fitting objective

The noise is normal with one constant scale, $`y_i = h_\theta(R_i) + \varepsilon_i`$ with $`\varepsilon_i \sim N(0, \sigma^2)`$ (ADR-0003). A family's parameters $`\theta`$ and $`\sigma`$ are chosen together by maximising the censored log-likelihood

```math
\ell(\theta, \sigma) = \sum_{i \,\text{exact}} \Bigl[\log \phi\Bigl(\frac{y_i - h_\theta(R_i)}{\sigma}\Bigr) - \log \sigma\Bigr] + \sum_{i \,\text{censored}} \log\Bigl[\Phi\Bigl(\frac{u_i - h_\theta(R_i)}{\sigma}\Bigr) - \Phi\Bigl(\frac{l_i - h_\theta(R_i)}{\sigma}\Bigr)\Bigr],
```

where $`\phi`$ and $`\Phi`$ are the standard normal density and distribution function, and $`\Phi(\infty) = 1`$. An exact slot contributes the density of its residual. A censored slot contributes the probability that $`y_i`$ lies within its bounds, so it still counts as evidence that the price was at least $`l_i`$, instead of being dropped. This is Tobit regression, generalised to any curve and to interval censoring.

The interval term is a difference of two probabilities that can both round to 1 or to 0. It is computed as $`\log S(a) + \log\bigl(1 - S(b)/S(a)\bigr)`$ with $`S = 1 - \Phi`$ when $`a > 0`$, and as $`\log \Phi(b) + \log\bigl(1 - \Phi(a)/\Phi(b)\bigr)`$ otherwise, with each ratio formed from a difference of logs.

**No censored slots.** Then $`\ell = -\frac{1}{2\sigma^2}\sum_i \bigl(y_i - h_\theta(R_i)\bigr)^2 - n \log \sigma + \text{const}`$. For any $`\sigma`$ this is maximised over $`\theta`$ by least squares,

```math
\hat\theta = \arg\min_\theta \sum_i \bigl(y_i - h_\theta(R_i)\bigr)^2,
```

and then over $`\sigma`$ by $`\hat\sigma^2 = \frac{1}{n} \sum_i \bigl(y_i - h_{\hat\theta}(R_i)\bigr)^2`$. The least-squares estimates in the table below are therefore the answer when nothing is censored.

**With censored slots** there is no closed form. The least-squares fit to the lower bounds $`l_i`$ is the start, and $`\sigma`$ starts at its RMS residual. The mean of $`-\ell`$ is minimised by BFGS (`scipy.optimize.minimize`) over $`\theta_j / \lvert\theta_j^{\text{start}}\rvert`$ and $`\log \sigma`$. Dividing by the start puts every coordinate near 1 whatever its units, and $`\log \sigma`$ keeps $`\sigma`$ positive.

The cubic, signed quadratic and cubic with offset are linear in their parameters, $`h_\theta(R) = x(R)^\top \theta`$ for a feature vector $`x(R)`$. For them, setting the gradient of the sum of squares to zero gives the normal equations $`X^\top X \hat\theta = X^\top y`$, where row $`i`$ of $`X`$ is $`x(R_i)^\top`$. The exponential is not linear in $`\gamma`$, so its least-squares fit is itself iterative. The isotonic family has no fixed formula: it minimises the same sum over every non-decreasing $`h`$.

### Families

| Family | $`h(R)`$ | $`h'(R)`$ | Least-squares estimate |
| --- | --- | --- | --- |
| Cubic | $`a R^3`$ | $`3 a R^2`$ | $`\hat a = \sum_i y_i R_i^3 \big/ \sum_i R_i^6`$ |
| Signed quadratic | $`a\, \operatorname{sgn}(R)\, R^2 = a R \lvert R\rvert`$ | $`2 a \lvert R\rvert`$ | $`\hat a = \sum_i y_i R_i \lvert R_i\rvert \big/ \sum_i R_i^4`$ |
| Cubic with offset | $`a_0 + a_1 R + a_3 R^3`$ | $`a_1 + 3 a_3 R^2`$ | Normal equations with $`x(R) = (1, R, R^3)`$ |
| Exponential | $`\alpha + \beta \, (e^{\gamma R} - 1) / \gamma`$, and $`\alpha + \beta R`$ at $`\gamma = 0`$ | $`\beta e^{\gamma R}`$ | Iterative, from a profiled start (below) |
| Isotonic | Non-decreasing, linear between knots | Finite difference between knots | Pool adjacent violators; EM with censored slots (below) |

For the one-parameter families, $`X`$ is a single column $`x_i`$, so the normal equations reduce to $`\hat a = \sum_i x_i y_i / \sum_i x_i^2`$. That is $`x_i = R_i^3`$ for the cubic and $`x_i = R_i \lvert R_i\rvert`$ for the signed quadratic, whose square is $`R_i^4`$. The estimate is undefined when every $`R_i = 0`$. The cubic with offset needs at least three distinct $`R_i`$ for $`X^\top X`$ to be invertible.

The cubic and the signed quadratic pass through the origin, and both are odd functions, so they rise through zero residual load. The signed quadratic is $`R^2`$ for positive load and $`-R^2`$ for negative load. Its slope is continuous but its second derivative is not.

### Exponential

The exponential is written as $`h(R) = \alpha + \beta\,(e^{\gamma R} - 1)/\gamma`$, so $`h(0) = \alpha`$ and $`h'(0) = \beta`$. As $`\gamma \to 0`$ it tends to the straight line $`\alpha + \beta R`$, which is its value at $`\gamma = 0`$. The family is the same set of curves as $`\alpha' + \beta' e^{\gamma R}`$ with $`\alpha' = \alpha - \beta/\gamma`$ and $`\beta' = \beta / \gamma`$, plus that line. The other form cannot reach the line, and passing between concave ($`\gamma < 0`$) and convex ($`\gamma > 0`$) curves needs $`\beta' \to \pm\infty`$. Censored fits to the raw price head exactly there. $`(e^{\gamma R} - 1)`$ is computed with `expm1`, so it stays accurate for small $`\gamma R`$.

The sum of squares is minimised over $`(\alpha, \beta, \gamma)`$ by Levenberg–Marquardt (`scipy.optimize.curve_fit`), which needs a starting point. For fixed $`\gamma`$ the model is linear in $`(\alpha, \beta)`$ with features $`x(R) = \bigl(1, (e^{\gamma R} - 1)/\gamma\bigr)`$, so the normal equations give the best $`(\alpha, \beta)`$ exactly. The starting point is the best of these over a grid

```math
\gamma = \pm \frac{c}{\max_i R_i - \min_i R_i}, \qquad c \in \{10^{-1}, \dots, 10^{1}\} \text{ (21 log-spaced values)}.
```

Dividing by the range of $`R`$ keeps $`\gamma R`$ of order one whatever the units. $`\gamma = 0`$ is left out of the grid so that every start has a scale for $`\gamma`$, which the likelihood search divides by. The fit can still reach it. The fit needs at least three distinct $`R_i`$. With censored slots, this least-squares fit to the lower bounds is the start for the likelihood.

### Isotonic

The least-squares isotonic fit solves

```math
\min_{h_1 \le h_2 \le \dots \le h_n} \sum_j w_j \bigl(\bar y_j - h_j\bigr)^2,
```

where $`R_1 < \dots < R_n`$ are the distinct residual loads, $`\bar y_j`$ is the mean of the $`y_i`$ at $`R_j`$ and $`w_j`$ is how many there are. Merging ties this way leaves the least-squares solution unchanged. The pool adjacent violators algorithm solves it exactly. The solution is constant on blocks of neighbouring $`R_j`$. Each block becomes one knot at its weighted mean residual load, $`\sum w_j R_j / \sum w_j`$ over the block, with the block's value.

With censored slots, $`\ell(h, \sigma)`$ is maximised over non-decreasing $`h`$ by expectation–maximisation (EM). It starts from the least-squares fit to the lower bounds, with $`\sigma`$ the RMS residual, and repeats two steps:

- **E-step.** Each censored slot is replaced by the mean $`m_i`$ and variance $`v_i`$ of $`y \sim N(h(R_i), \sigma^2)`$ truncated to $`[l_i, u_i]`$. With $`a_i = (l_i - h(R_i))/\sigma`$, $`b_i = (u_i - h(R_i))/\sigma`$ and $`Z_i = \Phi(b_i) - \Phi(a_i)`$,

  ```math
  m_i = h(R_i) + \sigma\,\frac{\varphi(a_i) - \varphi(b_i)}{Z_i}, \qquad
  v_i = \sigma^2 \left[1 + \frac{a_i \varphi(a_i) - b_i \varphi(b_i)}{Z_i} - \left(\frac{\varphi(a_i) - \varphi(b_i)}{Z_i}\right)^2\right],
  ```

  with $`b_i \varphi(b_i) = 0`$ when $`u_i = \infty`$. An exact slot has $`m_i = y_i`$ and $`v_i = 0`$.
- **M-step.** $`h`$ becomes the least-squares isotonic fit to the $`m_i`$, and

  ```math
  \sigma^2 = \frac{1}{N} \sum_i \bigl[v_i + (m_i - h(R_i))^2\bigr].
  ```

  where $`N`$ is the number of slots. Without the $`v_i`$ term $`\sigma`$ would shrink every round, because $`m_i`$ is less spread than the $`y_i`$ it stands in for.

Each round maximises the expected complete-data log-likelihood, so $`\ell`$ never falls. EM stops when a round raises $`\ell / N`$ by less than $`10^{-10}`$. The fit fails if that takes more than 10 000 rounds. On the price data EM stops within about 200 rounds. Running on to 20 000 rounds raises $`\ell / N`$ by at most about $`10^{-8}`$ more. A few single values of $`h`$ still move by up to about $`\sigma`$, because $`\ell`$ is nearly flat in those directions. With no censored slot, the start is already the answer.

If every slot at the highest residual loads is censored with no upper bound, $`\ell`$ has no maximum: raising $`h`$ on those loads alone makes every one of those slots more likely. So the slots above the highest $`R_i`$ that has a finite $`u_i`$ are left out, and the curve is flat beyond its last knot. In 2021 this leaves out the top 294 slots, and in 2022 the top 86, so the isotonic fit understates the top of the curve in those years.

Between knots $`(\rho_m, v_m)`$ the curve is linear, and beyond the first and last knot it is flat. The slope is the finite difference of the segment that contains $`R`$:

```math
h'(R) = \frac{v_{m+1} - v_m}{\rho_{m+1} - \rho_m} \quad \text{for } \rho_m \le R < \rho_{m+1},
```

and $`0`$ outside the knots. Placing knots at block means instead of at every $`R_j`$ avoids a staircase: with a knot at every $`R_j`$, the slope would be zero inside each block and very large across the narrow gap between blocks.

### Evaluation

A fitted curve is scored on one year of slots. Every error is in £/MWh: each prediction is turned back into a price, $`\hat\pi_t = k_t\,h(R_t)`$ for the fuel-adjusted target and $`h(R_t)`$ for the raw one, which is the same formula with $`k_t = 1`$. Censored slots have no exact price, so they are left out of every error.

**Level.** The residual of an exact slot is

```math
\varepsilon_t = \pi_t - k_t\,h(R_t),
```

and the RMSE is $`\sqrt{\operatorname{mean}_t \varepsilon_t^2}`$, overall, by season (DJF, MAM, JJA, SON) and by Europe/London hour of day. The same $`\varepsilon_t`$ over the training slots are the residuals saved for anchoring.

**Slope.** Later milestones move load and read off the price change, so they rely on the slope more than the level. For two consecutive exact slots half an hour apart,

```math
\Delta\pi_t = \pi_{t+1} - \pi_t \quad\text{is compared with}\quad k_t\,h'(R_t)\,\Delta R_t, \qquad \Delta R_t = R_{t+1} - R_t,
```

and the slope error is the RMSE of their difference, $`d_t`$.

**Where batteries operate.** An uncoordinated fleet is run over the training years at the Agile prices of those days. Let $`n_t`$ be its net battery power, the sum over homes of import minus demand: positive while charging, negative while discharging. Each slot is weighted by $`w_t = \lvert n_t \rvert`$, on the charging side when $`n_t > 0`$ and the discharging side when $`n_t < 0`$. Each side reports

```math
\sqrt{\frac{\sum_t w_t\, d_t^2}{\sum_t w_t}} \quad\text{and}\quad \frac{\sum_t w_t\, k_t\, h'(R_t)}{\sum_t w_t},
```

the weighted slope error over the slope pairs, and the weighted mean slope over every slot. Censored slots count towards the mean slope, because it needs no price. The spread between families of that mean slope shows how much they disagree where batteries actually work.

**Censored slots.** Two scores use the slots that the errors above leave out. The held-out log-likelihood is $`\ell(\theta, \sigma) / N`$ over every slot of the year, exact and censored, with the fitted $`\theta`$ and $`\sigma`$: the fitting objective, evaluated on data the curve did not see. It is in target units, so it compares families of one target but not the raw target with the fuel-adjusted one. The hit rate is the share of censored slots with $`l_t \le h(R_t) \le u_t`$, that is, whose predicted price lies within the slot's price bounds.

**Brackets.** To show how much the treatment of censored slots moves a curve, each family is fitted to each training year alone three ways: with censored slots dropped, with each taken as exactly its lower bound, and by the censored likelihood. Each fit reports its parameters and $`h'(R_{95})`$, the slope at the year's 95th percentile of residual load, where most censored slots are.

**Sanity.** $`h'(R)`$ is checked on a 200-point grid over the training range of $`R`$: its minimum should not be negative. $`h`$ and $`h'`$ are also reported at the lowest $`R`$, which is negative, and at the highest.

### Anchoring

A fleet adds load $`b_t`$ (GW) to slot $`t`$ of a historical day. The new wholesale price keeps the slot's residual $`\varepsilon_t`$ and moves along the fitted curve:

```math
\pi'_t = k_t\, h(R_t + b_t) + \varepsilon_t = \pi_t + k_t \bigl[h(R_t + b_t) - h(R_t)\bigr].
```

For the raw target $`k_t = 1`$ and the curve is in £/MWh, so this is $`\pi'_t = \pi_t + f(R_t + b_t) - f(R_t)`$. With $`b_t = 0`$ it returns the historical price exactly.

Holding $`\varepsilon_t`$ at its historical value assumes that what the curve does not explain (outages, interconnector flows, bidding, anything else not in $`R_t`$ and $`k_t`$) would have happened the same way whatever the fleet did. Only the part of the price that the curve explains responds to the added load.

**Censored slots.** A censored slot has no exact $`\pi_t`$, only bounds $`[\pi_t^-, \pi_t^+]`$. It is anchored on the fitted price clipped to those bounds,

```math
\hat\pi_t = \min\bigl(\max(k_t\, h(R_t),\ \pi_t^-),\ \pi_t^+\bigr), \qquad \pi'_t = \hat\pi_t + k_t \bigl[h(R_t + b_t) - h(R_t)\bigr],
```

with $`\pi_t^+ = \infty`$ when only a lower bound is known. The curve's own prediction is the best guess of the price, and clipping keeps the anchor consistent with what was observed. The implied residual is zero when the prediction lies within the bounds.

**Back to Agile rates.** Each $`\pi'_t`$ is turned into an Agile import rate by the forward formula in `docs/data/agile.md`, with the same product and peak window that the inversion used, and then VAT. Days of the Energy Price Guarantee (1 October 2022 to 30 June 2023) are rejected: its discount is known only for region C in the first quarter, so the billed rate cannot be recomputed for the rest.

## Fleet in the loop

Up to here a home's tariff $`p_t`$ is data: the historical Agile rate, whatever the fleet does. This section makes the tariff depend on the fleet's own charging, through the price curve, and states the condition that the fleet and the prices must then meet together. Each day is solved on its own, as in the one-home problem, because (TERMINAL) closes every day.

### Added load

Home $`j`$, one of the $`N_b`$ simulated homes with a battery, has net battery power

$$
n_{jt} = c_{jt} - d_{jt} = g_{jt} - L_{jt},
$$

by (BALANCE): positive while charging, negative while discharging. Its demand $`L_{jt}`$ is already inside the historical residual load $`R_t`$, so only the battery adds load. The simulated batteries stand for $`M`$ batteries nationally, and add

$$
b_t = \kappa \sum_{j=1}^{N_b} n_{jt},
  \qquad
\kappa = \frac{M}{N_b \cdot 10^{6}} \ \text{GW per kW},
\tag{LOAD}
$$

to slot $`t`$. This assumes the national fleet behaves like the simulated batteries: the same mix of homes and batteries, facing the same prices. $`N_b`$ counts only homes with a battery, so $`M`$ alone sets the national fleet, whatever share of simulated homes has one (local penetration). With $`M = 0`$ or $`N_b = 0`$, $`b_t = 0`$ and prices are historical.

### Price as a function of load

The tariff a home faces in slot $`t`$ when the fleet adds $`b`$ GW is the anchored wholesale price of [Anchoring](#anchoring), turned into an Agile rate:

$$
P_t(b) = A_t\Bigl(\pi_t + k_t \bigl[h(R_t + b) - h(R_t)\bigr]\Bigr),
\tag{PRICE}
$$

where $`A_t`$ is the forward Agile formula with VAT for slot $`t`$, in pence per kWh (`docs/data/agile.md`), and a censored slot uses the clipped anchor $`\hat\pi_t`$ in place of $`\pi_t`$. $`P_t(0)`$ is the historical rate.

**$`P_t`$ never decreases.** If $`h' \ge 0`$, the anchored price does not fall as $`b`$ grows. $`A_t`$ multiplies the wholesale price by a positive regional factor, adds the peak adder, and takes the minimum with the cap, so it does not decrease either. Everything below depends on this. It is why the main model's slope must not change sign ([ADR-0004](decisions/0004-price-curve-model.md)): with the cubic with offset, $`P_t`$ can fall at the top of the range. $`P_t`$ is strictly increasing wherever $`h' > 0`$ and the rate is below the cap.

### Equilibrium

Each home takes prices as given. One home's battery is a few kW against a national residual load of tens of GW, so it has no measurable effect on the price, and it does not plan for one. Home $`j`$ solves the one-home problem with tariff $`p_t = P_t(b_t)`$.

A fleet schedule $`n^*`$, with added load $`b^*`$ from (LOAD), is an **equilibrium** when every home's schedule is optimal at the prices it causes:

$$
n^*_j \ \text{solves the one-home problem with } p_t = P_t(b^*_t), \qquad j = 1, \ldots, N_b.
\tag{EQ}
$$

This is a fixed point. Schedules set prices through (LOAD) and (PRICE), and prices set schedules through the one-home problem. Up to milestone 4, every run used $`b_t = 0`$, which is (EQ) only when the fleet is too small to move the price.

### The equilibrium as one optimisation

Define

$$
\Phi(n) = \frac{\Delta}{\kappa} \sum_{t=0}^{T-1} \int_0^{b_t} P_t(\beta)\, d\beta,
  \qquad b_t = \kappa \sum_j n_{jt}.
\tag{POTENTIAL}
$$

Its derivative with respect to one home's power in one slot is

$$
\frac{\partial \Phi}{\partial n_{jt}} = \Delta\, P_t(b_t),
$$

which is exactly what an extra kW in slot $`t`$ costs that home in (COST) at prices $`P_t(b_t)`$, since $`g_{jt} = L_{jt} + n_{jt}`$. So the optimality conditions for minimising $`\Phi`$ over every home's feasible set, jointly, are the conditions that each home's schedule is optimal at the prices it causes. Because each $`P_t`$ never decreases, each integral is a convex function of $`b_t`$, and $`b_t`$ is linear in $`n`$, so $`\Phi`$ is convex. With (MODE) dropped, each home's feasible set is a polyhedron. The equilibria of (EQ) are then exactly the minimisers of $`\Phi`$. This is the potential-game argument that traffic assignment uses for drivers each choosing their own fastest route.

Units: $`P_t`$ is in pence per kWh and $`\beta`$ in GW, so the integral is in pence per kWh times GW. Dividing by $`\kappa`$ (GW per kW) gives pence per hour, and $`\Delta`$ (hours) gives pence.

**$`\Phi`$ is not the fleet's bill.** It is the area under the price curves. A home pays $`P_t`$ for its own extra kW but ignores that the kW raises the price for every other home. A fleet run as one buyer would minimise its total bill instead. That counts the rise and charges less into steep slots. The difference between the two outcomes is the cost of each home acting alone. It is not measured yet; see [Later extensions](#later-extensions).

**What is unique.** Where $`P_t`$ is strictly increasing, $`\Phi`$ is strictly convex in $`b_t`$, so the national added load $`b^*_t`$ is the same in every equilibrium. Which home supplies it is not. Two identical homes can swap slots without changing $`b^*`$ or anyone's prices. National results are therefore determined, but the flow through a transformer, which depends on which homes charge when, is not. See [Open choices](#open-choices).

### Computing it

Re-solving every home at the prices of the last schedule, and repeating, can cycle. Each home's problem is linear, so its schedule jumps between corners. If every home charges in the cheapest slot, that slot becomes the dearest, and every home moves to another slot together. Minimising $`\Phi`$ directly avoids this. Each integral is replaced by straight-line segments, which makes the whole fleet-day one linear program, solved once.

**Range of the added load.** In slot $`t`$ the batteries can add at least $`b^{\min} = -\kappa \sum_j \bar d_j`$ and at most $`b^{\max} = \kappa \sum_j \bar c_j`$, where $`\bar c_j`$ and $`\bar d_j`$ are home $`j`$'s charge and discharge limits. The range is the same in every slot. It is split into $`K`$ equal segments of width $`w = (b^{\max} - b^{\min}) / K`$, with breakpoints $`\beta_k = b^{\min} + k w`$, $`k = 0, \ldots, K`$.

**Segments.** On segment $`k`$ the integral $`J_t(b) = \int_0^{b} P_t(\beta)\, d\beta`$ is replaced by a straight line with slope

$$
\sigma_{tk} = \tfrac{1}{2}\bigl(P_t(\beta_{k-1}) + P_t(\beta_k)\bigr),
\tag{SEGMENT}
$$

the trapezoid estimate of the average of $`P_t`$ over the segment, in pence per kWh. Because $`P_t`$ never decreases, neither does $`\sigma_{tk}`$ in $`k`$. The approximation is then convex, so a minimiser fills the segments in order and no integer variables are needed.

**The linear program.** Variables, per slot, are the segment fills $`0 \le u_{tk} \le w`$, plus every battery home's $`c_{jt}`$, $`d_{jt}`$, $`g_{jt}`$ and state of charge of the one-home problem. It minimises

$$
\frac{\Delta}{\kappa} \sum_{t=0}^{T-1} \sum_{k=1}^{K} \sigma_{tk}\, u_{tk}
\tag{JOINT}
$$

subject to each home's (SOC), bounds, (BALANCE) and (TERMINAL), and, in every slot,

$$
\kappa \sum_j (c_{jt} - d_{jt}) = b^{\min} + \sum_{k=1}^{K} u_{tk}.
\tag{LINK}
$$

(JOINT) drops the constant $`J_t(b^{\min})`$. It has no term $`p_t g_{jt}`$: by (BALANCE), a home's import differs from its demand only by $`n_{jt}`$, so its cost enters through $`\Phi`$. Homes without a battery are not in the program. Their import is their demand. With $`M = 0`$ or $`N_b = 0`$, $`\kappa = 0`$, (JOINT) is undefined, and the run is the historical-price run of milestones 2–4.

**What the approximation costs.** The solution is the exact equilibrium of a stepped price that equals $`\sigma_{tk}`$ on segment $`k`$. Its error in slot $`t`$ is $`|P_t(b^*_t) - \sigma_{tk^*}|`$, where $`k^*`$ is the segment that holds $`b^*_t`$. This is at most the change in $`P_t`$ across one segment. The largest over slots is reported as the **linearisation error**, in pence per kWh.

**(MODE) is dropped.** The joint program is the relaxed problem of [The equilibrium as one optimisation](#the-equilibrium-as-one-optimisation). As in the one-home problem, charging and discharging in the same slot only pays when the marginal price there is negative. Every slot where a home does both, past $`10^{-6}`$ kW, is counted and reported. Such a schedule is not one a battery can run.

**Equilibrium check.** Let $`p^*_t = P_t(b^*_t)`$. Each battery home is solved again on its own at $`p^*`$, with the one-home solver, (MODE) included. Its **re-plan saving** is

$$
E_j = \Delta \sum_t p^*_t\, g^*_{jt} - \text{(its re-solved bill at } p^*),
\tag{CHECK}
$$

in pence, where $`g^*_{jt}`$ is its import in the joint solution. At an exact equilibrium $`E_j \le 0`$ for every home: no home can do better alone. $`E_j`$ can be slightly negative because the re-solve includes (MODE). The largest $`E_j`$ and the sum over homes are reported, and a run is flagged when the largest exceeds a set tolerance.

### Open choices

These are not settled by the argument above.

- **Which home supplies $`b^*`$.** The joint program returns one equilibrium, at a corner chosen by the solver. Every other split of the same $`b^*`$ among the homes that keeps each home optimal is also an equilibrium. Identical homes need not get identical schedules. Two allocations are reported:
  - **Joint.** Each home runs its schedule from (JOINT). This is an equilibrium, but which one is arbitrary as far as transformers are concerned.
  - **Re-planned.** Each home runs its own best schedule at $`p^*`$, from the equilibrium check. This is not an equilibrium: if every home re-plans alone at the same prices, they may herd again, and their national load differs from $`b^*`$. The difference is reported. It shows how fragile the spread is.

  Overloads depend on the allocation. National results do not.
- **National penetration $`M`$.** (LOAD) needs it. It is a sweep axis, separate from the share of homes on one transformer that have a battery (local penetration).
- **Range of the curve.** $`R_t + b_t`$ can leave the training range of $`R`$ (−0.5 to 42.0 GW over 2021–2024). The exponential's slope stays positive there, but its level is an extrapolation. Slots outside the range are counted.
- **Days that cannot be priced.** [Anchoring](#anchoring) rejects days of the Energy Price Guarantee, so they cannot be run in the loop.

### Market measures

These summarise one replication: one fleet, solved in the loop on each of its days $`d = 1, \ldots, D`$. $`B`$ is the set of homes with a battery, $`N_b = |B|`$, and $`N`$ is the number of homes. On day $`d`$, $`p^*_{dt} = P_t(b^*_{dt})`$ is the equilibrium price, $`p^0_{dt} = P_t(0)`$ the historical one, and $`c_{jdt}`$, $`d_{jdt}`$, $`g_{jdt}`$ and $`n_{jdt} = c_{jdt} - d_{jdt}`$ are home $`j`$'s schedule in the joint allocation. With $`M = 0`$ every price is historical and the schedules are the milestone-4 ones, so each measure below is also defined there, and each is compared with $`M = 0`$ on the same fleet and days.

**Peak added load** is the greatest $`b^*_{dt}`$ over the replication's days and slots, in GW. Its **hour** is $`\lfloor t / 2 \rfloor`$ for the earliest slot with the greatest fleet net battery power $`\sum_{j \in B} n_{jdt}`$, over all days. For $`M > 0`$ that is the slot of the peak added load, since $`b^*_{dt} = \kappa \sum_j n_{jdt}`$. With $`M = 0`$ the peak added load is 0 and the hour is that of the herd at historical prices.

**Saving per battery home** is a battery home's no-battery bill at $`p^*`$ minus its bill at $`p^*`$, averaged over battery homes and days, in pence per day:

$$
S = \frac{\Delta}{D\, N_b} \sum_{d=1}^{D} \sum_{j \in B} \sum_{t} p^*_{dt}\,\bigl(L_{jdt} - g_{jdt}\bigr)
  = -\frac{\Delta}{D\, N_b} \sum_{d,t} p^*_{dt} \sum_{j \in B} n_{jdt}.
$$

The second form shows that $`S`$ depends only on $`b^*`$, so it is the same for every equilibrium, however $`b^*`$ is split among the homes.

**Price change without a battery** is how much more a home pays for its demand, with no battery, at $`p^*`$ than at historical prices, averaged over homes and days, in pence per day:

$$
C = \frac{\Delta}{D\, N} \sum_{d=1}^{D} \sum_{j=1}^{N} \sum_{t} \bigl(p^*_{dt} - p^0_{dt}\bigr) L_{jdt}.
$$

The average is over every simulated home's demand, not only the homes without a battery. Demand is drawn the same way for both, and at local penetration 1 no home lacks a battery.

**Mean charging price** is the fleet's charge-weighted price, and the **mean discharging price** the discharge-weighted one, in pence per kWh:

$$
\bar p^{\,c} = \frac{\sum_{d,t} p^*_{dt} \sum_{j \in B} c_{jdt}}{\sum_{d,t} \sum_{j \in B} c_{jdt}},
  \qquad
\bar p^{\,d} = \frac{\sum_{d,t} p^*_{dt} \sum_{j \in B} d_{jdt}}{\sum_{d,t} \sum_{j \in B} d_{jdt}}.
$$

Each needs the fleet to charge, or discharge, at some point in the replication.

**Net power per battery home** in slot $`t`$ is $`\frac{1}{D N_b} \sum_{d} \sum_{j \in B} n_{jdt}`$, in kW. For $`M > 0`$ it is the mean $`b^*_{dt}`$ divided by $`M / 10^6`$, the national added load per million batteries in GW. With $`M = 0`$ it is the herd at historical prices on the same scale.

## Coordination

So far a transformer limit has been something to measure, not something to obey. Every home plans against its tariff and the network adds up what results. When enough homes chase the same cheap half-hour, the transformer that feeds their street carries more than it was built for, and nobody in the model minds.

This section asks what it takes to make the homes mind. The answer is a price. The network never tells a home "don't charge now"; it raises that home's price for that half-hour until charging then is no longer worth it ([ADR-0001](decisions/0001-network-as-a-price.md)). The idea is old and the economics behind it is the familiar one of scarcity: when something is in short supply, a price rations it. The only new questions are what the price should be and who sets it. The rest of this section answers them, first with a street of two homes and then in general.

### A street with two batteries

Take two homes on one street, fed by a transformer that can carry 1.5 kW. Each home has a small battery, 1 kWh and 2 kW, which starts and ends the day empty and loses nothing in storage. The day has four half-hours. Electricity costs 10, 20, 30 and 50 pence per kWh in them, in that order. Each home uses nothing until the last half-hour, when it draws 1 kW. Half an hour at 1 kW is 0.5 kWh.

Left alone, each home does the obvious thing. It charges 0.5 kWh in the cheapest half-hour, at 10 p, and uses it in the dearest, at 50 p. Its bill is 5 p instead of 25 p, a saving of 20 p. But both homes do the same, and charging 0.5 kWh in half an hour takes 1 kW, so the transformer carries 2 kW in the first half-hour. That is a third over its limit.

A coordinator who could see both homes would allow the street only 1.5 kW in the first half-hour, which is 0.75 kWh between them. The remaining 0.25 kWh has to come from the next cheapest half-hour, at 20 p. The street's bill rises from 10 p to 12.5 p. Obeying the limit costs the street 2.5 p.

### The marginal value of the transformer

Now ask a question an economist would ask. If the transformer could carry a little more in the first half-hour, how much would the street save?

Each extra kWh of room lets one kWh move from the 20 p half-hour back to the 10 p one. That saves 10 p. So an extra kWh of transformer capacity in the first half-hour is worth 10 p to the street. In every other half-hour the transformer already has room to spare, and an extra kWh there is worth nothing.

That number, the marginal value of the limit, is called its **shadow price**. It is a price because it is measured in pence per kWh and behaves like one. It is a shadow because nobody charges it: it is not on any tariff and no one pays it. It falls out of the optimisation as a by-product, the way the value of an hour of a scarce machine falls out of a factory's production plan.

Two facts about shadow prices follow from the definition. A limit with room to spare has a shadow price of zero, since more room is worth nothing. And a limit that binds has a positive one, since more room would let the street do better. Never both: either the transformer is below its limit, or its capacity has a value.

### From a shadow price to a real signal

Here is the useful part. Add the shadow price to the tariff each home sees. In the first half-hour the price becomes 10 + 10 = 20 p, the same as the second half-hour. The rush into the first half-hour was caused by its being 10 p cheaper than the next; that reason is now gone.

This is the sense in which the shadow price is the *right* adjustment rather than just a penalty. With it added, the coordinator's plan for the street is also the best plan each home could make for itself. No home has to be told what to do, or to know anything about the transformer or its neighbours. It needs one number per half-hour.

The same example shows the weakness. At 20 p and 20 p, each home is now exactly indifferent between the first two half-hours, and that is no accident: the shadow price is precisely the amount that removes the advantage of the crowded half-hour, and not a penny more. A home choosing for itself may still pick the first half-hour. If both do, the transformer is overloaded again. The price signal is correct and still not enough on its own, which is why the results report two outcomes, described below.

Economists will recognise the arrangement from electricity markets, where congestion on a transmission line makes prices differ between places ("locational marginal prices"). Here the congested line is a street transformer.

### The general rule

The rest of this section states the same ideas for any fleet and any network, so that the code can implement them exactly.

**Notation.** Nodes of the [Network](#network) tree are indexed by $`v`$. Node $`v`$ has limit $`\bar f_v`$ in kW (`limit_kw`), and $`V`$ is the set of nodes that have one. $`\mathcal{H}(v)`$ is the set of homes below $`v`$: those attached to it or to any node under it. $`\mathcal{A}(j)`$ is the set of limited nodes on the path from home $`j`$'s node up to the root, that node included. $`B`$ is the set of homes with a battery, as in [Market measures](#market-measures), and $`n_{jt} = c_{jt} - d_{jt}`$ is a home's net battery power, as in [Added load](#added-load).

**The limit.** The flow through a node is the grid import of every home below it. By (BALANCE) a home's import is its demand plus its net battery power, and a home without a battery imports just its demand:

$$
f_{vt} = \sum_{j \in \mathcal{H}(v)} L_{jt} + \sum_{j \in \mathcal{H}(v) \cap B} n_{jt}.
$$

The flow must stay under the limit. Written as energy over the half-hour,

$$
\Delta \sum_{j \in \mathcal{H}(v) \cap B} n_{jt} \;\le\; \Delta \Bigl(\bar f_v - \sum_{j \in \mathcal{H}(v)} L_{jt}\Bigr),
  \qquad v \in V,\ t = 0, \ldots, T - 1.
\tag{LIMIT}
$$

The right-hand side is the room the node has left once demand is served. It can be negative, and then the batteries below the node must discharge to make room. Both sides are multiplied by $`\Delta`$ so that the limit is in kWh and its shadow price is in pence per kWh, the same unit as the tariff.

**The coordinated program.** For $`M > 0`$ the coordinator solves the joint program of [Computing it](#computing-it) with the limits added: minimise (JOINT) subject to each battery home's (SOC), bounds, (BALANCE) and (TERMINAL), (LINK) in every slot, and (LIMIT) for every limited node and slot. It is still one linear program per fleet-day. Its solution is written $`n^C`$, its added load $`b^C`$, and the prices it causes $`p^C_t = P_t(b^C_t)`$.

With $`M = 0`$ prices are historical, $`p^0_t = P_t(0)`$, and (JOINT) is undefined because $`\kappa = 0`$. The coordinator then minimises the fleet's tariff bill, less the fixed cost of its demand,

$$
\Delta \sum_{t} p^0_t \sum_{j \in B} n_{jt},
\tag{JOINT-0}
$$

subject to the same constraints, and $`p^C = p^0`$. This is what $`\Phi`$ tends to as $`\kappa \to 0`$. The two-home street is this case.

When no limit binds, (LIMIT) rules out no schedule the joint program would choose. The coordinated program then has the same optimum as milestone 4.6: the same national added load, the same prices and the same national measures.

**Shadow prices.** $`\lambda_{vt} \ge 0`$ is the Lagrange multiplier of (LIMIT) at node $`v`$ in slot $`t`$: the fall in the program's optimum, in pence, per extra kWh of room at that node in that slot. As in the street, it is zero wherever the limit has room to spare:

$$
\lambda_{vt}\,\bigl(f_{vt} - \bar f_v\bigr) = 0.
$$

A home's import passes through every limited node above it, so its price adjustment is the sum of their shadow prices:

$$
a_{jt} = \sum_{v \in \mathcal{A}(j)} \lambda_{vt}
  \quad \text{pence per kWh}.
\tag{LOCAL}
$$

Its **local price** is $`p^C_t + a_{jt}`$. Homes under the same transformer share one local price.

**Why the local price is the right signal.** Add the limits to the objective, each weighted by its shadow price:

$$
\mathcal{L}(n, \lambda) = \Phi(n) + \Delta \sum_{v \in V} \sum_t \lambda_{vt}\,\bigl(f_{vt} - \bar f_v\bigr).
$$

Its derivative with respect to one home's power in one slot is

$$
\frac{\partial \mathcal{L}}{\partial n_{jt}} = \Delta\,\bigl(P_t(b_t) + a_{jt}\bigr),
$$

which is what an extra kW in that slot costs home $`j`$ in (COST), at tariff $`P_t(b_t)`$ and adjustment $`a_{jt}`$. The program is linear, so strong duality holds: there are shadow prices $`\lambda^*`$ at which $`n^C`$ also minimises $`\mathcal{L}(\cdot, \lambda^*)`$ with the limit rows removed. By the argument of [The equilibrium as one optimisation](#the-equilibrium-as-one-optimisation), every home's schedule in $`n^C`$ is then the best it could do alone at its local price. This is the street's "the coordinator's plan is also each home's own best plan", in general.

The converse fails, as it did in the street. A home solved alone at its local price may have several equally good schedules, and need not choose the one in $`n^C`$. Where a limit binds this is the rule, not the exception. The shadow prices need not be unique either, when the program is degenerate; the solver's are used.

### Two outcomes

Every run reports the two outcomes the street suggested:

- **Dispatched.** Each battery home runs the coordinator's schedule, after the tie-break below. Every limit holds, by construction.
- **Re-planned at local prices.** Each battery home is solved alone with the one-home solver, (MODE) included, at tariff $`p^C_t`$ and adjustment $`a_{jt}`$. This is what the price signal achieves by itself. Limits can be broken, and overloads are measured as in [Overload metrics](#overload-metrics).

In both, a household's bill is its tariff bill, $`\Delta \sum_t p^C_t g_{jt}`$. The adjustment is a signal, not a charge, and is left out.

### Who pays

In the street, the 2.5 p cost of the limit could fall entirely on one home, which charges its 0.5 kWh in the first half-hour while the other is pushed into the second. Or it could be shared. The street's total is the same either way, and the coordinator's program, like the joint program before it, does not care which. The solver picks whichever corner it reaches first. That is arbitrary, and arbitrary is a poor answer to the question "who pays?". So the coordinator makes a second choice: among the plans that are equally good for the fleet, it picks the one in which the worst-off home loses least.

A home's **loss** is what the limits cost it, at the prices of the coordinated outcome. Let $`Q_j`$ be home $`j`$'s lowest possible tariff bill at $`p^C`$ with no limits and no adjustment, from the one-home problem with (MODE) dropped. Then

$$
\ell_j = \Delta \sum_t p^C_t\, g_{jt} - Q_j
  \quad \text{pence}.
\tag{LOSS}
$$

A home cannot do better than its own best plan, so $`\ell_j \ge 0`$. The prices and the $`Q_j`$ are fixed by the first solve, so $`\ell_j`$ is linear in the home's import.

The tie-break is a second linear program. Let $`\Phi^C`$ be the optimum of the coordinated program. Then

$$
\begin{aligned}
\text{minimise}\quad & z \\
\text{subject to}\quad & \ell_j \le z, \quad j \in B, \\
& \text{(JOINT)} \le \Phi^C + \varepsilon, \\
& \text{every constraint of the coordinated program,}
\end{aligned}
\tag{FAIR}
$$

with (JOINT-0) in place of (JOINT) when $`M = 0`$. $`z`$ is the largest loss of any home. The tolerance $`\varepsilon`$ is 0.01 pence per fleet-day: enough to keep the second program feasible when the first optimum is known only to the solver's precision, and too small to move the prices. The dispatched schedules are the solution of (FAIR). The shadow prices come from the first solve.

In the street, (FAIR) splits the 2.5 p evenly. Each home charges 0.375 kWh at 10 p and 0.125 kWh at 20 p, a bill of 6.25 p and a loss of 1.25 p. In a larger fleet, minimising the largest loss does not make everyone lose the same: a home whose transformer never binds loses nothing, and is not made to pay. It only stops the cost from landing wherever the solver happened to put it.

### When a limit cannot be met

Sometimes demand alone exceeds a transformer's limit by more than the batteries below it can discharge. Then no plan obeys the limit, and the program has no solution. Rather than drop such a day, which would drop exactly the days that matter, each (LIMIT) row is given a slack $`e_{vt} \ge 0`$, in kWh, on its right-hand side, and

$$
\theta \sum_{v \in V} \sum_t e_{vt}
$$

is added to the objective, with $`\theta = 1000`$ pence per kWh. That is far above any price the curve produces, so the slack is used only when nothing else works. Where it is used, the overload is reported as **unavoidable**, by node and slot, and the shadow price there equals $`\theta`$. This is the exact-penalty method: as long as $`\theta`$ is larger than every shadow price of the program without slack, the two programs agree whenever the limits can be met.

### Who-pays measures

These summarise one replication. Home $`j`$'s loss on day $`d`$ is $`\ell_{jd}`$, in the dispatched outcome, and its mean loss is $`\bar\ell_j = \frac{1}{D} \sum_d \ell_{jd}`$, in pence per day.

- **Mean loss** is $`\bar\ell_j`$ averaged over battery homes.
- **90th-percentile loss** and **largest loss** are taken over the battery homes' $`\bar\ell_j`$.
- **Share losing more than 5 p/day** is the fraction of battery homes with $`\bar\ell_j > 5`$.
- **Binding split** is the mean loss over homes whose $`a_{jt}`$ is positive in at least one slot of the replication, and over the rest.

The fleet's **cost of coordination** is the paired difference in saving per battery home ([Market measures](#market-measures)) between milestone 4.6 and the dispatched outcome, on the same fleet and days. It is not the mean loss, and the difference between them is informative. The loss compares two plans at the same prices. The saving compares each outcome at its own prices, and obeying the limits moves the national load and so the prices. The gap between the two measures is the part of the cost that travels through the price.

Homes without a battery are not dispatched, but their bills move with the prices. Their price change is computed as in [Market measures](#market-measures), at $`p^C`$.

## Later extensions

These are not part of the model above.

- **Export payments.** A separate export power and an export price, so the house can be paid for power sent to the grid.
- **Solar.** Photovoltaic generation as a further inflow on the bus, reducing what the load and the charger draw from the grid.
- **Degradation.** A cost on throughput or on cycles, so the bill is no longer import cost alone.
- **One buyer.** The fleet run as a single buyer, minimising its total bill rather than $`\Phi`$, so that it counts how its own charging raises the price. Comparing that with the equilibrium measures what each home acting alone costs the fleet.
- **Forecasts.** Demand and import prices are data in this problem. A later model can replace them with predictions and say how the schedule is revised when those predictions change.
