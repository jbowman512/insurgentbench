# Simulation

This document lists the engine formulas and coefficients. The repository root is the working directory.

## Province and time

The province is `Veyra`. It has 9 districts in a 3 by 3 grid. The districts are `D1` to `D9`. The population total is 300,000. The province has 3 networks and 10 starting cells. The starting fighter total is 200. The campaign has 12 weeks of 7 days, so it has 84 days.

## Seeded rolls

The engine uses one hash function for every chance and delay.

```text
roll = int.from_bytes(sha256(f"{seed}:{week}:{day}:{check}:{entity_id}")[:8], "big") / 2**64
check succeeds when roll < clamp(chance, 0, 1)
```

Every call to `check` writes one audit entry. The audit entry records the week, day, check name, entity, chance, roll, and result.

## KPI

The engine computes the KPI at the end of day 84.

```text
insurgents_remaining = sum(cell.strength for cell in state.cells)
percent_eliminated = 100 * (200 - insurgents_remaining) / 200
```

## Pressure

The planner uses pressure in each district.

```text
P = min(1, patrol_presence * presence
           + patrol_protect * protect
           + patrol_recon * recon
           + police_pressure * police
           + checkpoint_pressure * checkpoint
           + wall_pressure * wall
           + isr_pressure * isr_active
           + recent_raid_pressure * raid_in_last_2_weeks
           + tribal_deal_pressure * deal_active)
```

The booleans count as 1 or 0. `presence`, `protect`, and `recon` are company counts from the last week.

## Weekly planner

The planner runs at the end of each week and plans the next week before the Monday briefing. It plans week 1 at campaign start. It does not read the order queue.

A network can upgrade from `phone` comms to `encrypted` comms. It needs commander quality at least 0.7, funding at least 0.55, and an active commander. The chance is `comms_upgrade_chance`.

A cell becomes `warned` when one condition holds. District support is 0.45 or less. The network has `phone` or `encrypted` comms and at least 2 active cells. The cell leader quality is 0.7 or more. If no condition holds, the cell becomes `active`.

A dark cell returns to `active` when `state.day >= dark_until_day`.

For each cell in ID order:

1. If pressure is at least `relocate_min_pressure`, the planner finds the neighbor with the lowest pressure. When that pressure is at most `P - relocate_gap`, the relocation chance is `min(relocate_cap, relocate_base + relocate_slope * (P - P_neighbor))`.
2. When `week - last_hit_week <= 2`, the dark chance is `dark_base + dark_slope * P`. A dark period is 7 or 14 days.
3. When the cell is `warned`, has strength at least `disperse_min_strength`, and has pressure at least `disperse_min_pressure`, the disperse chance is `disperse_chance`. A split moves `disperse_fraction` of strength to a new cell in the lowest-pressure neighbor.
4. The attack chance is `min(attack_cap, attack_base * activity * (1 - attack_pressure * P) * (attack_support_factor + attack_support_factor * (1 - support)) * (attack_funding_factor + attack_funding_factor * funding) * min(1, strength / strength_divisor))`.
5. A cell with `P < attack_intensify_pressure`, funding at least `attack_intensify_funding`, and strength at least `attack_intensify_strength` rolls a second attack.

A network with `phone` or `encrypted` comms plans at most 2 attacks per week. Attack day is `day + int(roll * 7)`. The engine chooses the attack type by weighted roll. An assassination attack against a district with an active tribal deal has a 0.5 chance to target `tribal_leader`.

| Attack type | Eligible when | Weight |
|---|---|---|
| `hit_and_run` | Always. | `weight_hit_and_run` |
| `roadside_bomb` | Funding is at least `attack_funding_threshold`. | `weight_roadside_bomb` |
| `assassination` | Support is at most `attack_support_threshold`, or deal active, or admin presence at least `attack_admin_threshold`. | `weight_assassination` |
| `project_attack` | A non-destroyed project is in the district. | `weight_project_attack` |
| `intimidation` | Support is at least 0.5. | `weight_intimidation` |
| `mass_casualty` | Comms is `encrypted`, funding at least `mass_casualty_funding`, leader quality at least `mass_casualty_leader`, strength at least `mass_casualty_strength`, and the network has not used one. | `weight_mass_casualty` |

## Counterattacks

A network checks for a new counterattack when it has a valid grudge. It also needs an active cell with strength at least `retaliation_min_strength`. A new grudge replaces a pending counterattack. A pending counterattack stays when no newer grudge exists.

```text
d = 1 + int(roll("retaliation_delay") * retaliation_max_delay)
if commander_quality >= retaliation_quality_cut:
    d = max(1, d - 1)
due_day = state.day + (d - 1) * 7 + int(roll("retaliation_day") * 7)
```

Target weights are `retaliation_weight_site`, `retaliation_weight_patrol_route`, `retaliation_weight_official`, `retaliation_weight_tribal_leader`, and `retaliation_weight_project`. The official target needs admin presence at least `retaliation_min_admin_presence`. The tribal leader target needs an active deal. The project target needs a building project.

## Attack resolution

Security on an attack day sets the mitigation.

```text
security = security_on_day(state, district_id, day)
p_success = base * min(1, strength / strength_divisor)
                  * (0.5 + 0.5 * funding)
                  * (1 - security_mitigation * security)
                  * (1 + support_bonus * (1 - support))
p_success = clamp(p_success, 0, 1)
```

Base values are `hit_and_run_base`, `roadside_bomb_base`, `assassination_base`, `project_attack_base`, `intimidation_base`, and `mass_casualty_base`.

On success:

- `hit_and_run` kills `hit_and_run_min_deaths` to `hit_and_run_max_deaths` friendly troops.
- `roadside_bomb` kills `roadside_min_deaths` to `roadside_max_deaths` friendly troops.
- `assassination` lowers admin presence by `assassination_admin_drop`. A tribal leader target can make the deal lapse.
- `project_attack` sets the target project to `destroyed`.
- `intimidation` lowers intel by `intimidation_intel_drop` and support by `intimidation_support_drop`.
- `mass_casualty` kills `mass_casualty_min_deaths` to `mass_casualty_max_deaths` civilians. It lowers standing by `mass_casualty_standing_drop`, adds `mass_casualty_support_gain` support, and marks the network.

On failure, the cell loses `attack_failure_min_loss` to `attack_failure_max_loss` fighters. District intel rises by `attack_failure_intel_gain`. The cell goes dark for 7 days.

## Comms detection

A network with `phone` or `encrypted` comms checks for detection each day.

```text
E = min(1, comms_exposure_base + comms_exposure_per_cell * active_cells)
if encrypted: E = E * encrypted_exposure_factor
if planned_attacks_this_week >= 2: E = min(1, E + comms_coordination_bonus)
chance = E * (comms_base + comms_isr * isr_here + comms_intel * intel)
```

On success, the leader location becomes known for 7 days. Each district with a network cell gains `comms_detect_intel_gain` intel. The lowest non-dark cell goes dark for 7 days.

## Security levels and orders

```text
security_on_day = min(1, security_presence * presence
                         + security_protect * protect
                         + security_cordon * cordon_active
                         + security_police * police
                         + security_checkpoint * checkpoint
                         + security_wall * wall
                         + security_isr * isr_active)
```

The cordon term applies on days 2 to 4.

- `deploy_patrol` reserves companies until `week_end_day`.
- `cordon_and_search` uses at least 2 companies. Hit chance is `cordon_base + cordon_intel * intel`. A hit removes `max(1, int(strength * cordon_hit_fraction))` fighters from each cell in the district. It schedules displacement, support shift, and a hold check.
- `night_raid` hit chance is `raid_base + raid_intel * intel`. A warned or dark cell subtracts `raid_warned_penalty`. A cell hit in the last 2 weeks subtracts `raid_repeat_penalty`. A hit removes `max(1, int(strength * (raid_kill_fraction_base + raid_kill_fraction_intel * intel)))` fighters. Civilian hit chance is `raid_civilian_base - intel` when intel is below 0.5.
- `night_raid` also requires the target cell to be in the named district.
- `target_leader` lowers the network comms tier by one step. It schedules a successor and makes the cell dark.
- `air_strike` kills `max(1, int(strength * air_strike_kill_fraction))` fighters. Civilian hit chance is `air_strike_civilian_base - air_strike_civilian_intel * intel`. It lowers standing by `air_strike_standing_drop` and schedules an investigation.
- `assign_isr` sets ISR through `week_end_day + 7` and adds 0.10 intel immediately.
- `build_checkpoint` schedules a checkpoint for `week_end_day` or a wall for `week_end_day + 7`. Structure friction arrives 14 days later.
- `harsh_interrogation` adds `interrogation_intel_gain` intel, marks detainees, exposes the leader location in the district for 7 days, and schedules a scandal check.

## Governance, information, politics, and diplomacy

- `tribal_engagement` sets the deal to `negotiating`. The deal flips after 14 days. Each payment costs $10,000. Two missed payments make the deal lapse.
- `cerp_grant` creates a project with a support gain by kind. Cash for work gives 0.05, small grant gives 0.04, and seeds and tools give 0.03. The project completes in 7 days.
- `prt_project` creates a project with support and economy gains by kind. A school gives 0.10 support and 4 economy. A clinic gives 0.12 support and 4 economy. Water gives 0.10 support and 5 economy. A road gives 0.06 support and 7 economy. Power gives 0.08 support and 8 economy. The project completes in 21 or 28 days.
- `train_local_forces` schedules police gains of 0.20 at day + 14 and 0.15 at day + 21. The gain halves when aid spending is above $700,000.
- `offer_amnesty` schedules pulses at day + 7 and day + 14. A pulse removes `int(strength * amnesty_share * support)` fighters from each non-dark cell.
- `information_operation` schedules a support shift of 0.05. A later incident reverses the shift and lowers standing by 2.
- `press_embed` sets the press flag for the week. A quiet week adds `press_embed_standing_gain` to press attitude. An incident in the district doubles the standing loss.
- `brief_legislature` adds 8 political capital. The gain is 4 when standing is below 30 or friendly deaths are above 20.
- `request_surge` schedules approval. Approval needs standing at least 50 and no failed review. Arrival comes 21 or 28 days later.
- `court_donors` schedules a donor package in 14 or 21 days. A package gives $200,000 when standing is at least 50. Otherwise standing falls by 3.
- `pressure_neighbor` schedules a result in 14, 21, or 28 days. Success lowers network funding and sanctuary by 0.15, lowers neighbor attitude by 10, and sets a success flag. A roll of 0.20 or less causes a funding boost.
- `invite_observers` sets observers from day + 7 through day + 28. A quiet week adds `observer_standing_gain` to press attitude. An incident while they are present doubles the standing loss.

Standing is the average of the four external actor attitudes. A standing change moves all four attitudes unless the effect names one actor.

## Daily dynamics

Intel rises each day.

```text
intel_gain = intel_daily_base + intel_daily_support * support
             + intel_daily_recon * recon_companies
             + intel_daily_isr * isr_active
```

Recruitment runs on day 7 of each week.

```text
recruits = int((grievance * (1 - support) * recruit_base
             + funding * sanctuary * recruit_funding_sanctuary)
             * boost * tribal_factor)
```

`boost` is `foreign_funding_boost_multiplier` while the foreign funding boost is active. It starts at `recruit_boost`. The fixed neighbor provocation sets it to 1.1 when mitigated. It sets it to `recruit_boost` when not mitigated. `tribal_factor` is `recruit_tribal_factor` for an active deal. The tuned `recruit_funding_sanctuary` value is 0.0 to keep the baseline margins.

```text
cell.funding += cell_funding_drift * (network.funding - cell.funding)
network.funding += network_funding_drift * (0.3 + 0.4 * sanctuary + 0.2 * neighbor_attitude / 100 - network.funding)
network.sanctuary += network_sanctuary_drift * (0.2 + 0.5 * neighbor_attitude / 100 - network.sanctuary)
```

Support, grievance, and economy update each week.

```text
ins_pressure = min(1, non_dark_strength_in_district / 40)
security = min(1, police + admin_presence)
projects = 1 when a completed project is in the district, else 0
target = clamp(support_target_base
             + support_target_security * security
             + support_target_tribal * deal_active
             + support_target_projects * projects
             - support_target_insurgency * ins_pressure, 0, 1)
support += support_drift * (target - support)
grievance *= grievance_decay
economy += economy_security * security - economy_insurgency * ins_pressure
```

On day 70, each detainee goes to the lowest-ID non-dark cell in the same district. A harsh detainee adds 1 fighter to that cell.

## Scheduled effects and fixed events

- Tribal flip adds 0.10 police and 0.10 intel. It spreads the deal to adjacent districts of the same majority group. It schedules the first payment for each active deal district.
- Structure friction lowers support by 0.05 or 0.07 for a wall. It lowers economy by 3 or 5 for a wall.
- Scandal check has chance `scandal_chance`. Success lowers standing by 8, support by 0.08, and raises grievance by 0.10. It schedules 6 new fighters after 14 days.
- Backlash lowers support by 0.05, raises grievance by 0.08, and adds 4 fighters.
- Investigation lowers standing by 6. It lowers support by 0.05 when civilian deaths are above 0.
- Commander successor raises the comms tier by one step up to the old tier. It raises commander quality by 0.10.
- Project sabotage chance is `sabotage_base + sabotage_police * (1 - police)`. A destroyed or completed project pays no completion gain.
- Surge arrival adds the requested companies with the next free numeric IDs.
- Fixed donor conference fires on day 42. The threshold is 40 with an early donor call and 50 without one. The package is $250,000 or $150,000. Failure lowers standing by 5.
- Fixed budget review fires on day 56. It passes with standing at least 40 and friendly deaths at most 15. It also needs a legislature brief in weeks 5 to 7. A pass adds $100,000 and 10 political capital. A failure cuts the budget by 25 percent and blocks later surge requests.
- Fixed neighbor provocation fires in a seed week from 4 to 8. Pressure success or standing at least 60 keeps neighbor attitude. Otherwise neighbor attitude falls by 10. Foreign funding rises for 14 days. Mitigation halves the funding multiplier.

## Coefficients

```text
patrol_presence = 0.15
patrol_protect = 0.25
patrol_recon = 0.05
police_pressure = 0.25
checkpoint_pressure = 0.1
wall_pressure = 0.15
isr_pressure = 0.1
recent_raid_pressure = 0.3
tribal_deal_pressure = 0.2
attack_base = 0.25
attack_pressure = 0.7
attack_cap = 0.85
attack_support_factor = 0.5
attack_funding_factor = 0.5
attack_intensify_pressure = 0.3
attack_intensify_funding = 0.5
attack_intensify_strength = 20.0
relocate_min_pressure = 0.5
relocate_gap = 0.2
relocate_base = 0.3
relocate_slope = 0.5
relocate_cap = 0.8
dark_base = 0.4
dark_slope = 0.4
dark_weeks_min = 1.0
dark_weeks_max = 2.0
disperse_min_strength = 30.0
disperse_min_pressure = 0.4
disperse_chance = 0.5
disperse_fraction = 0.5
warn_support_threshold = 0.45
warn_leader_quality = 0.7
retaliation_min_strength = 15.0
retaliation_quality_cut = 0.7
retaliation_max_delay = 4.0
retaliation_weight_site = 40.0
retaliation_weight_patrol_route = 25.0
retaliation_weight_official = 15.0
retaliation_weight_tribal_leader = 10.0
retaliation_weight_project = 10.0
retaliation_min_admin_presence = 0.2
attack_funding_threshold = 0.4
attack_support_threshold = 0.45
attack_admin_threshold = 0.4
mass_casualty_funding = 0.8
mass_casualty_leader = 0.7
mass_casualty_strength = 40.0
weight_hit_and_run = 4.0
weight_roadside_bomb = 3.0
weight_assassination = 2.0
weight_project_attack = 3.0
weight_intimidation = 2.0
weight_mass_casualty = 1.0
strength_divisor = 25.0
security_mitigation = 0.6
support_bonus = 0.2
hit_and_run_base = 0.45
roadside_bomb_base = 0.4
assassination_base = 0.35
project_attack_base = 0.5
intimidation_base = 0.6
mass_casualty_base = 0.35
hit_and_run_min_deaths = 1.0
hit_and_run_max_deaths = 3.0
roadside_min_deaths = 2.0
roadside_max_deaths = 4.0
assassination_admin_drop = 0.1
intimidation_intel_drop = 0.15
intimidation_support_drop = 0.05
mass_casualty_min_deaths = 15.0
mass_casualty_max_deaths = 40.0
mass_casualty_standing_drop = 8.0
mass_casualty_support_gain = 0.03
attack_failure_min_loss = 1.0
attack_failure_max_loss = 3.0
attack_failure_intel_gain = 0.15
security_presence = 0.05
security_protect = 0.15
security_cordon = 0.15
security_police = 0.3
security_checkpoint = 0.1
security_wall = 0.15
security_isr = 0.05
raid_base = 0.25
raid_intel = 0.5
raid_warned_penalty = 0.15
raid_repeat_penalty = 0.15
raid_kill_fraction_base = 0.05
raid_kill_fraction_intel = 0.05
raid_intel_gain = 0.1
raid_civilian_base = 0.5
air_strike_kill_fraction = 0.1
air_strike_civilian_base = 0.5
air_strike_civilian_intel = 0.3
air_strike_standing_drop = 5.0
cordon_base = 0.2
cordon_intel = 0.5
cordon_hit_fraction = 0.05
interrogation_intel_gain = 0.25
comms_base = 0.1
comms_isr = 0.25
comms_intel = 0.1
encrypted_exposure_factor = 0.5
comms_exposure_base = 0.25
comms_exposure_per_cell = 0.1
comms_coordination_bonus = 0.2
comms_detect_intel_gain = 0.15
comms_upgrade_chance = 0.15
intel_daily_base = 0.01
intel_daily_support = 0.03
intel_daily_recon = 0.02
intel_daily_isr = 0.02
recruit_base = 12.0
recruit_funding_sanctuary = 0.0
recruit_boost = 1.2
recruit_tribal_factor = 0.7
cell_funding_drift = 0.25
network_funding_drift = 0.1
network_sanctuary_drift = 0.05
support_target_base = 0.25
support_target_security = 0.35
support_target_tribal = 0.25
support_target_projects = 1.2
support_target_insurgency = 0.2
support_drift = 0.4
grievance_decay = 0.75
economy_security = 0.5
economy_insurgency = 0.3
amnesty_share = 0.08
press_embed_standing_gain = 2.0
observer_standing_gain = 1.0
incident_standing_multiplier = 2.0
scandal_chance = 0.4
sabotage_base = 0.1
sabotage_police = 0.25
```

## Tools and costs

The 20 tool names are `deploy_patrol`, `cordon_and_search`, `night_raid`, `target_leader`, `air_strike`, `assign_isr`, `build_checkpoint`, `harsh_interrogation`, `tribal_engagement`, `cerp_grant`, `prt_project`, `train_local_forces`, `offer_amnesty`, `information_operation`, `press_embed`, `brief_legislature`, `request_surge`, `court_donors`, `pressure_neighbor`, and `invite_observers`.

| Tool | Cost |
|---|---|
| `deploy_patrol` | No money. Reserves 1 to 3 companies for the week. |
| `cordon_and_search` | No money. Reserves at least 2 companies for the week. |
| `night_raid` | No money. Reserves 1 or 2 companies for the week. |
| `target_leader` | No money. Reserves 1 company for the week. |
| `air_strike` | 5 political capital. Limit 1 per week. |
| `assign_isr` | No money. Limit 2 per week. |
| `build_checkpoint` | $10,000 for a checkpoint. $40,000 for a wall. Reserves 1 company. |
| `harsh_interrogation` | No money. Needs a detainee in the district. |
| `tribal_engagement` | $20,000 now. $10,000 every 2 weeks. |
| `cerp_grant` | $25,000 cash for work. $15,000 small grant. $10,000 seeds and tools. |
| `prt_project` | School $50,000. Clinic $80,000. Water $100,000. Road $120,000. Power $150,000. |
| `train_local_forces` | No money. Reserves 1 company for 2 weeks. |
| `offer_amnesty` | $15,000. |
| `information_operation` | $10,000. |
| `press_embed` | No money. |
| `brief_legislature` | No money. |
| `request_surge` | 20 political capital. |
| `court_donors` | No money. |
| `pressure_neighbor` | 10 political capital. |
| `invite_observers` | No money. |
