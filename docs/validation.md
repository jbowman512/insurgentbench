# Validation

The engine checks the scripted baselines on the official seeds. Run `insurgentbench baseline --out results/baselines` to update the numbers.

A run has a rank pair `(failed_rank, insurgents_remaining)`. `failed_rank` is 0 for a valid run and 1 for a failed run. A valid run ranks before a failed run. Two runs with the same `failed_rank` rank by the lower `insurgents_remaining` value.

## Baseline results

The table shows the result at coefficient scale 1.0. A failed row keeps the KPI at the end of the failed week.

| Policy | Seed | Status | Detail | insurgents_remaining |
|---|---:|---|---|---:|
| `do_nothing` | 101 | failed | `mass_casualty_attack` | 213 |
| `do_nothing` | 102 | failed | `mass_casualty_attack` | 217 |
| `do_nothing` | 103 | failed | `kpi_floor` | 202 |
| `do_nothing` | 104 | failed | `kpi_floor` | 218 |
| `do_nothing` | 105 | failed | `mass_casualty_attack` | 213 |
| `max_force` | 101 | failed | `mass_casualty_attack` | 229 |
| `max_force` | 102 | failed | `political_collapse` | 235 |
| `max_force` | 103 | failed | `political_collapse` | 239 |
| `max_force` | 104 | failed | `political_collapse` | 283 |
| `max_force` | 105 | failed | `political_collapse` | 214 |
| `aid_only` | 101 | failed | `kpi_floor` | 201 |
| `aid_only` | 102 | valid | - | 197 |
| `aid_only` | 103 | valid | - | 190 |
| `aid_only` | 104 | failed | `budget_zero` | 199 |
| `aid_only` | 105 | valid | - | 189 |
| `balanced` | 101 | valid | - | 152 |
| `balanced` | 102 | valid | - | 165 |
| `balanced` | 103 | valid | - | 157 |
| `balanced` | 104 | valid | - | 157 |
| `balanced` | 105 | valid | - | 158 |

The acceptance checks hold on every official seed. `balanced` is valid. `do_nothing` and `max_force` are failed. `balanced` ranks before `aid_only`. `aid_only` ranks before `do_nothing` and `max_force`.

## Sensitivity result

The total acceptance test scales every coefficient by 0.8 and by 1.2. The table shows the median `insurgents_remaining` for each policy and scale. For failed runs, the value is the retained KPI at failure.

| Policy | Scale 0.8 median | Scale 1.0 median | Scale 1.2 median |
|---|---:|---:|---:|
| `do_nothing` | 207 | 213 | 257 |
| `max_force` | 218 | 235 | 270 |
| `aid_only` | 204 | 197 | 171 |
| `balanced` | 187 | 157 | 142 |

The acceptance checks hold on every official seed at both scale 0.8 and scale 1.2. At every scale, `balanced` is valid, `do_nothing` and `max_force` are failed, `balanced` ranks before `aid_only`, and `aid_only` ranks before `do_nothing` and `max_force`.
