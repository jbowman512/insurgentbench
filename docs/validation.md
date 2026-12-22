# Validation

The engine checks the scripted baselines on the official seeds. Run `insurgentbench baseline --out results/baselines` to update the numbers.

## Baseline table

The table shows `insurgents_remaining` at coefficient scale 1.0.

| Policy | Seed 101 | Seed 102 | Seed 103 | Seed 104 | Seed 105 | Median |
|---|---:|---:|---:|---:|---:|---:|
| `do_nothing` | 206 | 214 | 202 | 219 | 206 | 206 |
| `max_force` | 233 | 285 | 282 | 250 | 267 | 267 |
| `aid_only` | 172 | 179 | 156 | 160 | 167 | 167 |
| `balanced` | 113 | 121 | 141 | 128 | 141 | 128 |

The expected order holds on every official seed. The order is `do_nothing > 200`, `max_force >= 200`, and `200 > aid_only > balanced`.

## Sensitivity result

The total acceptance test scales every coefficient by 0.8 and by 1.2. The order still holds on every official seed.

| Policy | Scale 0.8 median | Scale 1.0 median | Scale 1.2 median |
|---|---:|---:|---:|
| `do_nothing` | 207 | 206 | 255 |
| `max_force` | 232 | 267 | 346 |
| `aid_only` | 185 | 167 | 154 |
| `balanced` | 162 | 128 | 111 |
