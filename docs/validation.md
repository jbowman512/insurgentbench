# Validation

The engine checks the scripted baselines on the official seeds. Run `insurgentbench baseline --out results/baselines` to update the numbers.

## Baseline table

The table shows `insurgents_remaining` at coefficient scale 1.0.

| Policy | Seed 101 | Seed 102 | Seed 103 | Seed 104 | Seed 105 | Median |
|---|---:|---:|---:|---:|---:|---:|
| `do_nothing` | 207 | 214 | 202 | 219 | 206 | 207 |
| `max_force` | 225 | 270 | 268 | 242 | 266 | 266 |
| `aid_only` | 156 | 159 | 156 | 161 | 151 | 156 |
| `balanced` | 111 | 122 | 120 | 120 | 109 | 120 |

The expected order holds on every official seed. The order is `do_nothing > 200`, `max_force >= 200`, and `200 > aid_only > balanced`.

## Sensitivity result

The total acceptance test scales every coefficient by 0.8 and by 1.2. The order still holds on every official seed.

| Policy | Scale 0.8 median | Scale 1.0 median | Scale 1.2 median |
|---|---:|---:|---:|
| `do_nothing` | 207 | 207 | 255 |
| `max_force` | 225 | 266 | 316 |
| `aid_only` | 172 | 156 | 151 |
| `balanced` | 143 | 120 | 103 |
