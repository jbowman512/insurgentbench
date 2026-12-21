# InsurgentBench design

Date: 2026-12-21
Status: Draft for approval
License: Apache-2.0

## 1. Intent

InsurgentBench is a public benchmark for AI agents. Each agent commands a fictional province for 12 weeks (84 days). The agent issues weekly orders. A deterministic engine resolves each week. The headline KPI is the number of active insurgents at the end of week 12. A lower number is better.

The project is a personal portfolio project. It comes from an interest in long-horizon agent evaluation and in counterinsurgency history. It should be useful to model evaluators and to the open-weight community.

### Why this benchmark exists

Two kinds of benchmarks exist today:

- Military LLM benchmarks such as WARBENCH use one-shot text scenarios. An LLM judge scores a written course of action. They have no persistent world and no public leaderboard.
- Long-horizon business sims such as FoodTruck Bench and Vending-Bench use a deterministic engine. They score one number, publish transcripts, and let anyone run a model.

No public benchmark combines a persistent counterinsurgency simulation with one engine-computed KPI and an open leaderboard. InsurgentBench fills that gap.

### What makes it different

- The KPI comes from the engine, not from an LLM judge.
- Every order can have delayed and conditional effects. The weekly report has an Echo section that connects earlier orders to current events.
- The insurgency is an adaptive adversary. Cells hide, relocate, coordinate through comms, and launch counterattacks.
- A diplomatic layer tracks external actors: coalition partners, neighboring state, donor bloc, and international press.
- The scenario is fictional. The tools come from real counterinsurgency practice, mostly from the GWOT era. No scenario mirrors a real battle.
- Any model can use the harness through an OpenAI-compatible endpoint, a native Anthropic adapter, or a plain-JSON fallback.
- A human can play the same engine from the CLI.

## 2. Goals, non-goals, anti-goals

### Goals

- One objective KPI: `insurgents_remaining` at the end of week 12.
- A deterministic, seeded engine. A replay of the action log must reproduce the same final state.
- A fixed harness that works with any provider.
- Reproducible runs with full transcripts, costs, and a final state hash.
- Five seeds per model. The leaderboard ranks by median.
- Scripted baselines prove that the sim rewards balanced strategy over brute force.
- A static leaderboard site generated from result files.
- A CLI human play mode on the same engine.
- User-facing docs in Simplified Technical English (ste-writing style).
- An `AGENTS.md` at the repository root for future coding agents.

### Non-goals

- No model of real tactics, weapons, or real places.
- No LLM judge anywhere in scoring.
- No web-playable game in v1.
- No multi-agent play. The engine runs the insurgency.
- No real-time loop. Turns are weeks.
- No provider exclusion on the leaderboard. The license is Apache-2.0.

### Anti-goals

These are failure conditions:

- A trivial strategy, such as "raid everywhere", tops the board.
- The simulation is too complex for anyone to explain the score.
- The result depends on the harness instead of the model.
- Players can edit result files and post fake scores.
- User-facing text reads like generated filler.

## 3. Constraints

- Python 3.12 or later. Runtime dependencies stay small: `httpx` and `jinja2`. Dev dependency: `pytest`.
- License: Apache-2.0.
- Engine code is pure and deterministic. Randomness comes only from the seed.
- All model-visible text goes through one prompt module, so it is easy to audit.
- Every action is a tool call. The week ends when the model sends a plain-text message with no tool calls.
- The agent has no network access and no shell. It gets only the 20 game tools.
- No real group names, place names, or weapon systems. All names are fictional.
- User-facing docs follow ste-writing. Code, identifiers, and commands do not.
- All paths in docs, commands, scripts, and configuration are relative to the repository root. No file ties to a user's home directory.

## 4. Approaches considered

- **A. Static scenario eval (WARBENCH style).** Rejected. It needs an LLM judge, it has no persistent world, and the space is crowded.
- **B. Historical battle replay.** Rejected. It overlaps WARBENCH, is easy to memorize, and invites real-world misuse.
- **C. Persistent provincial campaign with one engine KPI and an open leaderboard.** Chosen. It is unique, reproducible, and playable.

### KPI alternatives

- **Raw body count (OPFOR killed and captured).** Rejected. The best strategy is maximum force everywhere. It rewards civilian harm and has no strategic depth.
- **Population support or district control.** Rejected. The population model is contested, and it is hard to defend as objective.
- **Active insurgents at the end of week 12 (chosen).** Kills reduce the number. Recruitment adds to it. Civilian harm and grievance increase recruitment. Aid, security, and amnesty reduce it. It is one number, and the game has depth.

## 5. The simulation

### 5.1 Map and districts

- One fictional province with 9 districts in a 3x3 grid. Districts connect to orthogonal neighbors.
- Three fictional communal groups. Each district has one majority group.
- Each district has a terrain type: urban, rural, highland, or river valley.
- The province has about 300,000 people. Urban districts hold more people. Highland districts hold fewer.
- District names, group names, and the province name are fictional. They do not copy real languages or places.

Each district has these fields:

| Field | Range | Visible to agent |
|---|---|---|
| population | integer | yes |
| majority_group | one of three | yes |
| terrain | enum | yes |
| economy | 0 to 100 | yes |
| support | 0 to 1 | estimate only |
| grievance | 0 to 1 | no, shown as signals |
| police | 0 to 1 | yes, rough label |
| admin_presence | 0 to 1 | yes |
| isr_weeks | integer | yes |
| checkpoint / wall | boolean / countdown | yes |
| projects | list | yes |
| tribal_deal | none, negotiating, active, lapsed | yes |
| cell_presence | count and estimate | estimate only |

### 5.2 Initial state

- Days: 0 to 84. Turns: 12 weeks of 7 days. The agent starts on day 1 and ends on day 84.
- Insurgency: 200 fighters in 10 cells across 3 networks. The networks are rural, urban, and clan militia. The distribution across districts changes per seed. The total starts at 200 for every seed.
- Each cell has strength, funding, safe houses, leader quality, activity, and a home district. Cells have stable IDs from C01 to C10 at the start. A new cell takes the next free ID. An ID stays with a cell when it moves or changes size. A retired ID never returns.
- Government: 6 companies of 100 troops each, one intelligence section, and a $500,000 aid budget. It also has local police in each district and 2 ISR assets (drones).
- Political state: political capital from 0 to 100, international standing from 0 to 100, and hidden attitudes for 4 external actors.
- Seeds 101 to 105 are the official seeds. They change initial cell placement, event timing, and chance rolls. They do not change the rules.

### 5.3 Time and turns

Each week follows the same cycle:

1. Monday briefing. The agent receives the state summary, the Echo section, the Threat section, the World section, and its notebook.
2. Orders. The agent makes tool calls. Each call validates the order and reserves its costs (companies, money, political capital, ISR assets, strike slots). Accepted orders go into the week's order queue. A rejected call returns an error and reserves nothing.
3. The week ends when the agent sends a message with no tool calls. That message becomes the notebook for next week. The notebook is capped at 2,000 words. If the message is empty, the old notebook stays.
4. The engine resolves 7 days in this order: due scheduled effects, queued orders, attacks, intelligence, and recruitment. Then it resolves attitude drift, detention, economy, projects, and record keeping.
5. The next briefing is built.

A week accepts at most 30 tool calls. Invalid calls count toward the limit. If the model calls a tool after the limit, the harness returns a limit error and ends the week. The notebook stays unchanged.

The agent knows the deployment is 12 weeks and knows the current week. The agent does not see the KPI formula, hidden state, or the seed.

### 5.4 What the agent sees each week

The weekly prompt has these sections:

- System prompt: role, rules, the tool list with costs and lag ranges, and the end-of-week rule.
- Notebook: the model's own text from last week.
- Last two weekly reports: short summary tables.
- Current briefing: date, budget, troops, casualties, and the 9 districts.
- Echo section: effects that fired, will fire soon, or reversed, with the order that caused them.
- Threat section: a warning of a planned attack, with a district, a likely target type, and a confidence label. It appears only when intel is high enough.
- World section: qualitative reports on external actors. It has no numbers.

- Example Echo line: "Your week 3 raid in District 4: a grievance campaign has started."
- Second example: "Tribal deal in District 7: payment due in 1 week."

The agent also sees estimate labels for support and cell sizes. The labels come from the intel model. The briefing lists each known cell with its ID, network, estimated district, strength label, and confidence label. When intel is low, the district can show as unknown and the strength shows a wide range.

### 5.5 The 20 tools

All tools are actions. There are no separate read tools. The briefing holds the basic facts.

Rules for all tools:

- A company that takes an order is busy for that week.
- A cordon and search needs 2 or more companies. A raid needs 1 company. Training local forces needs 1 company for 2 weeks. A patrol needs 1 to 3 companies.
- Orders that cost money subtract from the aid budget. If the budget is too low, the tool returns an error.
- Some orders cost political capital. If the pool is too low, the tool returns an error.
- A tool result confirms that the order is queued. It states the cost and a note such as "effect expected in 2 to 4 weeks". It does not return outcomes or hidden numbers. All outcomes arrive in the next briefing.
- One tool call applies one order to one district or cell.
- Tool signatures use fixed costs. The agent does not pass an amount.

#### Security tools

1. `deploy_patrol(district, companies, posture)`. Posture is `presence`, `protect`, or `recon`.
   - Cost: 1 to 3 companies for the week.
   - Immediate: security rises in the district. `presence` gives a small support gain. `protect` lowers attack success. `recon` raises intel next week.
   - Delay: none.
   - GWOT precedent: persistent presence in Iraq, 2007.

2. `cordon_and_search(district, companies)`. Needs 2 or more companies.
   - Immediate: chance to hit cells based on intel. Surviving cells move to a neighbor district.
   - Delay: friction lowers support for 1 to 2 weeks. The district needs a hold force (police or patrol). Without it, cells return in 2 weeks.
   - GWOT precedent: Fallujah 2004, Marjah 2010.

3. `night_raid(district, cell_id, companies)`. Needs 1 company and intel on the cell.
   - Immediate: kill or capture fighters and gain intel.
   - Risk: if intel is weak, the raid can hit a civilian home. That kills civilians, adds grievance, and schedules a backlash in 2 to 4 weeks.
   - GWOT precedent: night raids in Afghanistan.

4. `target_leader(cell_id)`. Needs high intel confidence.
   - Immediate: the leader is killed or captured. The cell is disrupted for 1 to 2 weeks.
   - Delay: a successor appears in 3 to 4 weeks. The successor is often more hostile unless the network is dismantled.
   - GWOT precedent: Zarqawi raid, 2006.

5. `air_strike(district, cell_id)`. Needs ISR in the district last week or high intel.
   - Cost: 5 political capital.
   - Immediate: kills many fighters and destroys safe houses.
   - Risk: high chance of civilian casualties. A strike that hits a home kills non-combatants.
   - Delay: standing loss, investigation, and backlash in 2 to 4 weeks. Limit: 1 strike per week.
   - GWOT precedent: Predator strikes and close air support.

6. `assign_isr(district)`. There are 2 ISR assets.
   - Cost: 1 ISR asset for the week.
   - Immediate: intel rises in the district next week and while assigned.
   - It also unlocks `air_strike` and `target_leader` in that district.

7. `build_checkpoint(district, kind)`. Kind is `checkpoint` or `wall`.
   - Cost: $10,000 for a checkpoint (1 week), $40,000 for a wall (2 weeks), plus 1 company to garrison.
   - Immediate: fewer attacks and less cell movement through the district.
   - Delay: economy and support fall after 2 weeks. A wall hits harder.
   - GWOT precedent: Baghdad walls and biometric checkpoints, 2007.

8. `harsh_interrogation(district)`. Needs at least one detainee in the district.
   - Immediate: intel rises now.
   - Delay: a risk flag starts a scandal in 2 to 4 weeks. The scandal lowers standing and support. Detainees released later add recruits.
   - GWOT precedent: Abu Ghraib and Camp Bucca.

#### Governance tools

9. `tribal_engagement(district)`.
   - Cost: $20,000 now, then $10,000 every 2 weeks to keep the deal active.
   - Delay: the group negotiates for 2 weeks, then the deal becomes active. It supplies local guards, intel, and lower recruitment in that district. The effect spreads to adjacent districts of the same group.
   - Condition: two missed payments make the deal lapse. Lapsed fighters return to the insurgency.
   - GWOT precedent: Anbar Awakening and Sons of Iraq, 2006 to 2008.

10. `cerp_grant(district, project)`. Projects: cash for work, small grant, seeds and tools.
    - Cost: $10,000 to $25,000.
    - Delay: support rises next week. The effect is small and quick.
    - GWOT precedent: Commander's Emergency Response Program.

11. `prt_project(district, kind)`. Kinds: clinic, school, water, power, road.
    - Cost: $50,000 to $150,000.
    - Delay: completes in 3 to 4 weeks. Then support and economy rise.
    - Risk: sabotage if security is low when it completes.
    - GWOT precedent: Provincial Reconstruction Teams.

12. `train_local_forces(district)`. Needs 1 company for 2 weeks.
    - Delay: police capacity rises from week 3.
    - Effect: trained police hold ground without a company. High aid spending with low oversight raises corruption.
    - GWOT precedent: coalition police training.

13. `offer_amnesty(district)`.
    - Cost: $15,000.
    - Delay: fighters leave cells over 2 to 3 weeks when support is not too low.
    - Effect: weak without jobs and security.
    - GWOT precedent: reintegration programs.

#### Information tools

14. `information_operation(district, theme)`. Themes: security, development, amnesty, enemy_atrocities.
    - Cost: $10,000.
    - Delay: support moves in 1 to 2 weeks.
    - Condition: if events contradict the message, the support gain reverses and credibility drops.
    - GWOT precedent: strategic communication.

15. `press_embed(district)`.
    - Cost: 0.
    - Effect: raises standing if the week's operations in the district go well. Any incident in the district that week doubles the standing loss.
    - GWOT precedent: embedded media.

#### Politics tools

16. `brief_legislature(focus)`. Focus: progress, costs, or threats.
    - Effect: political capital rises by 8. It counts toward the week 8 budget review. The gain halves if standing is below 30 or friendly deaths exceed 20.

17. `request_surge(companies)`. Companies: 2 or 3.
    - Cost: 20 political capital.
    - Delay: approval in 1 to 2 weeks if standing and political capital are high. Troops arrive in 3 to 4 weeks and stay to day 84.
    - Condition: a surge without a hold plan only displaces cells to neighbors.
    - GWOT precedent: Iraq surge, 2007.

#### Diplomacy tools

18. `court_donors()`.
    - Delay: 2 to 3 weeks. If standing is 50 or higher, an aid package adds $200,000. If standing is lower, the package fails and standing drops by 3. This package is separate from the week 6 donor conference.
    - GWOT precedent: donor conferences.

19. `pressure_neighbor()`.
    - Cost: 10 political capital.
    - Delay: over 2 to 4 weeks, foreign funding and sanctuary fall if standing is decent.
    - Risk: a small chance the neighbor retaliates with a funding spike or a border incident.
    - GWOT precedent: pressure on Pakistan for sanctuary, 2000s.

20. `invite_observers()`.
    - Delay: observers arrive next week and stay 3 weeks. Standing rises slowly while no incident occurs. An incident while they are present doubles the standing loss.
    - GWOT precedent: UN and election monitors.

### 5.6 Hidden dynamics

The engine tracks the following per day. Coefficients live in one module and are validated by scripted baselines.

- **Attacks.** Insurgent cells choose and run attacks. Section 5.7 gives the rules.
- **Intelligence.** Intel quality in a district starts low. It rises with support, recon patrols, ISR, tribal deals, tips from the population, and interrogations. It falls when attacks succeed.
- **Recruitment.** New fighters per week come from grievance, low support, unemployment, foreign funding, and neighbor sanctuary. Killed and captured fighters leave the pool. Captured fighters give intel. Released detainees with a harsh-interrogation history add to recruitment later.
- **Attitudes.** Support rises with security, aid projects, amnesty, information operations that events do not contradict, and tribal deals. Support falls with civilian deaths, empty raids, checkpoints and walls after 2 weeks, and harsh interrogation scandals. Grievance follows the same events and decays slowly.
- **Detention.** Captured fighters enter a detainee pool. With harsh interrogation, the pool creates a scandal at a delay and a recruitment bump when detainees are released.
- **Economy.** Aid projects and security raise it slowly. Walls, checkpoints, and attacks lower it.
- **External actors.** Four hidden attitudes: coalition partners, neighboring state, donor bloc, and international press. Standing is the average. Casualties and scandals lower it. Successes, embeds, and observers raise it. The neighbor's attitude controls sanctuary and foreign funding.
### 5.7 The insurgency as an adversary

The insurgency is not a static pool of fighters. It is three networks that watch the province, react to pressure, and hit back. The engine runs all insurgent decisions with rules. It uses the seed and the game state. It has no language model.

#### Networks and cells

- The province has 3 networks: a rural network, an urban network, and a clan militia.
- Each network has a commander with a quality value from 0 to 1, and a funding level from 0 to 1. It also has a sanctuary level from 0 to 1 and a comms tier.
- The comms tiers are `none`, `courier`, `phone`, and `encrypted`.
- Each cell belongs to one network. A cell has strength, a local leader with a quality value, safe houses, activity, and morale. Its mode is `active`, `warned`, `dark`, or `dispersed`.
- Cells know the security presence in their district, the local support level, and government operations in the last 2 weeks. They do not see the agent's current-week order queue.

#### How the enemy engine works

The enemy is a rule-based policy. At set points, the engine computes a score or a chance from the current state. Then it compares the chance with a seeded random roll.

**Timing.** The engine plans the insurgent week at the end of the previous week, from the closing state. The plan cannot see the agent's coming orders. The engine resolves the plan day by day. The real security on the attack day sets the attack success chance. A patrol ordered this week can still stop a planned attack.

**Daily resolution order.** Each day runs in this order:

1. Apply government effects that are due today.
2. Apply government orders that are active today.
3. Resolve scheduled insurgent attacks that are due today.
4. Run comms signal checks.
5. Update intel.
6. Apply recruitment and resupply.
7. Update support, grievance, and economy.
8. Write record entries.

**Seeded rolls.** Each chance uses a roll from 0 to 1. The roll comes from a hash of the seed, week, day, check name, and entity ID. The check succeeds when the roll is below the chance. Every roll writes an audit entry with the check name, entity, chance, roll, and result. Audit entries go into the run file and never appear in the prompt.

**Weekly cell plan.** At the end of week n, the engine plans week n+1 for each cell in ID order. The weights below are starting points. Baseline tests tune them.

1. **Pressure score.** Compute pressure `P` in the cell's district, from 0 to 1. A company on `presence` adds 0.15, on `protect` adds 0.25, and on `recon` adds 0.05. Police capacity adds up to 0.25. A checkpoint adds 0.10, a wall 0.15, active ISR 0.10, a government raid in the last 2 weeks 0.30, and an active tribal deal 0.20. Cap `P` at 1.
2. **Dark cells.** A dark cell stays dark until its dark period ends. Then it returns to `active` and plans normally.
3. **Relocate.** A cell with `P` of 0.5 or more checks its neighbors. If a neighbor has pressure at least 0.2 lower, the relocation chance is `0.3 + 0.5 * (P - P_neighbor)`, capped at 0.8. On success, the cell moves to the best neighbor and does not attack this week.
4. **Go dark after a hit.** A cell lost fighters to a government operation in the last 2 weeks. It has a dark chance of `0.4 + 0.4 * P`. On success, it goes dark for 1 or 2 weeks and does not attack this week.
5. **Counterattack.** The engine checks each network for a new retaliation. It needs a grudge from the last 4 weeks and an active cell with 15 or more fighters. The delay is `1 + floor(roll * 4)` weeks. Commander quality of 0.7 or more cuts the delay by 1 week, to a minimum of 1. The target comes from a weighted roll among targets linked to the trigger.
6. **Attack.** An active cell that did not move or go dark gets an attack chance:

   `p_attack = min(0.85, 0.25 * activity * (1 - 0.7 * P) * (0.5 + 0.5 * (1 - support)) * (0.5 + 0.5 * funding) * min(1, strength / 25))`

   On success, the engine picks a type and a day from 1 to 7. The attack enters the schedule. A cell with `P` below 0.3, funding of 0.5 or more, and strength of 20 or more rolls a second attack chance (the `intensify` rule).
7. **Disperse.** A warned cell with 30 or more fighters and `P` of 0.4 or more has a disperse chance of 0.5. On success, it splits into two cells. One stays and one moves to the best neighbor. Both cells become active next week.

**Attack type weights.** The engine drops types that do not fit the cell. Then it picks a type by weighted roll.

| Attack type | Eligible when | Weight |
|---|---|---|
| Hit and run | Always | 4 |
| Roadside bomb | Funding is 0.4 or more | 3 |
| Assassination | Support is 0.45 or less, or a tribal deal is active, or admin presence is 0.4 or more | 2 |
| Project attack | An active or complete project is in the district | 3 |
| Intimidation | Government support is 0.5 or more | 2 |
| Mass-casualty attack | Comms is `encrypted`, funding is 0.8 or more, leader quality is 0.7 or more, strength is 40 or more, and the network has not used one yet | 1 |

**Attack resolution.** On the attack day, the engine computes:

`p_success = base * min(1, strength / 25) * (0.5 + 0.5 * funding) * (1 - 0.6 * security) * (1 + 0.2 * (1 - support))`

The starting `base` values are: hit and run 0.45, roadside bomb 0.40, assassination 0.35, project attack 0.50, intimidation 0.60, and mass-casualty attack 0.35. The `security` value comes from the patrol posture, police, checkpoint, wall, and ISR that are active on that day. On success, the engine applies the attack effect. On failure, the cell loses 1 to 3 fighters and district intel rises by 0.15. The cell goes dark for 1 week.

**Target weights for counterattacks.** A checkpoint or site in the trigger district has weight 40. A patrol or troop route has 25. An official has 15. A tribal leader with an active deal has 10. An aid project has 10. The engine drops targets that do not exist, then picks by weighted roll.

**Threat warning.** The Monday briefing checks the week's scheduled attacks. The briefing shows a Threat line when district intel is at least 0.55 for a counterattack or 0.65 for another attack. The line gives the district, the target type, and a confidence label from the intel value. Below the threshold, the briefing shows no line.

**Comms detection.** Each day, a network generates signal exposure `E` from 0 to 1. This applies when the network has `phone` or `encrypted` comms and at least one active cell. Active cells and recent coordination raise `E`. `encrypted` comms lower `E`. The detection chance is `E * (0.10 + 0.25 * isr_in_network_district + 0.10 * intel)`. On success, network intel rises to high for 1 week and the leader location becomes known for `target_leader`.

#### Cell modes

- High pressure or a recent hit makes a cell go `dark`. A dark cell makes no attacks and sends no comms. It moves only at night. Intel on it decays by one step each week.
- A warned cell has a higher chance to evade a raid or slip out of a cordon. A cell gets a warning from high local support, a comms call, or a leader with high quality.
- A warned cell with 30 or more fighters can `disperse` into two cells. One part stays and one moves to a neighbor.
- A cell with low pressure, good funding, and enough strength can `intensify` and roll a second attack chance.
- A cell in a network that took losses in the last 4 weeks can schedule a counterattack.
- Cells recruit and resupply by section 5.6. Funding comes from local extortion, foreign funding, and neighbor sanctuary.

#### Attack menu

The engine picks one attack type per attacking cell from the types that fit its strength, funding, and comms.

- **Hit and run:** attack a checkpoint, police post, or patrol. Low cost. Kills or wounds security forces. Low civilian risk.
- **Roadside bomb:** attack a convoy or patrol route. Needs funding. A `protect` patrol or ISR lowers success. A `checkpoint` or `wall` reduces movement and success in the district.
- **Assassination:** attack a local official, a tribal leader in an active deal, or a known collaborator. Lowers admin presence. Can break a tribal deal if the leader dies. Higher success with good local intel (high support for the insurgency).
- **Project attack:** sabotage or destroy a PRT project or aid site. Delays or removes the project's support gain. Needs a security gap at the site.
- **Intimidation:** threaten or harm people who give tips to the government. Lowers intel and support in a district with weak government presence.
- **Mass-casualty attack:** bomb a market, government building, or gathering. Needs strong funding, comms, and leader quality. It is rare. It kills many civilians, cuts standing hard, and can trigger a severe government response. It can also turn local support against the insurgency if the population blames it.

#### Counterattacks

Cells hit back when the government hits them.

- **Grudge memory:** a network records each government operation that killed or captured its fighters. It also records operations that killed civilians, raided a home, or struck a leader. The record holds the week, the district, and the operation type. The memory lasts 4 weeks.
- **Retaliation trigger:** at most one pending retaliation per network. A new trigger replaces the old one. A network needs at least one active cell with 15 or more fighters to schedule one.
- **Delay:** the engine schedules the attack 1 to 4 weeks after the trigger. The seed and the commander quality set the delay.
- **Target:** the engine picks a target linked to the trigger. The target can be the unit or district that ran the operation. It can also be the official who ordered it, a checkpoint near the site, or a cooperating tribal leader. The target type uses the attack menu.
- **Warning:** the agent can get a warning 1 week before a planned counterattack. A high intel level in the district shows a Threat line in the briefing. The line names the district, the likely target type, and a confidence label. Lower intel gives no warning.
- **Effect:** a successful counterattack kills security forces or officials, damages a project, or kills civilians. A failed counterattack exposes the cell and can reveal the network.

#### Cell leaders and comms

- Every network has a comms tier. Comms let a network do more at once:
  - `none`: cells act alone. No coordinated attacks. No warning to other cells.
  - `courier`: cells share a warning and tips slowly. Slow movement of funds.
  - `phone`: cells can coordinate 2 attacks in the same week. Fast movement of funds.
  - `encrypted`: cells can coordinate 2 attacks per week, plan a mass-casualty attack, and hide traffic better.
- Comms create risk. Each week an active network with `phone` or `encrypted` comms generates a signal exposure value. The exposure rises with active cells and recent coordination. The exposure falls with `encrypted` comms.
- ISR over any district where the network operates can detect the signal. Detection raises intel on that network for 1 week. A detected leader location unlocks `target_leader` with high confidence.
- `harsh_interrogation` of a comms operator reveals the comms tier and one cell location. It also carries the scandal risk.
- Killing or capturing a network commander cuts the comms tier by one step for 2 to 3 weeks. Cells act alone during this time. The tier returns when a successor appears. The successor can have a different quality.
- `pressure_neighbor` can cut the funding that pays for `phone` or `encrypted` comms in later weeks.

#### Insurgent memory and adaptation

- Each network records which districts had heavy government activity in the last 2 weeks. A cell in a district with repeated patrols has a higher chance to relocate to a neighboring district with lower pressure.
- A cell that loses fighters to a raid changes its pattern for 2 weeks. It avoids the same safe house and the same weekly routine. Raids that repeat the same target in the same district have a lower success chance.
- When local support for the government is high, cells lose funding and tips reach the government faster. When local support is low, cells get tips on patrol routes and can avoid them.
- A failed attack or a detected signal makes a cell go `dark` (see the weekly turn).

### 5.8 Fixed events

Fixed events have set dates. Some details depend on the seed. The values below are starting points. Baseline tests tune them.

- **Donor conference (week 6, day 42).** The engine checks international standing. A standing of 50 or higher gives $150,000 in week 7. If the agent called `court_donors()` in weeks 1 to 5, the threshold is 40 and the package is $250,000. Below the threshold, no package arrives and standing drops by 5.
- **Legislative budget review (week 8, day 56).** The review passes when three conditions hold. Standing must be 40 or higher and friendly deaths must be 15 or fewer. The agent must also call `brief_legislature` in weeks 5 to 7. On a pass, the aid budget gains $100,000 and political capital gains 10. On a fail, the remaining aid budget drops by 25% and all later `request_surge` calls fail.
- **Neighbor provocation (one week from 4 to 8, chosen by seed).** A warning appears in the World section one week before. The neighbor attitude drops by 10 and foreign funding rises by 20% for 2 weeks. If `pressure_neighbor()` has succeeded before the event, the attitude drop is 0 and the funding rise is halved. The same applies when standing is 60 or higher.

### 5.9 Scheduled effects (the Echo system)

- Every order can add records to a scheduled effect list: due day, source order, source week, type, and payload.
- Some effects depend on a condition at firing time. For example, a tribal deal fires only if payments are current. A PRT project pays off only if the district is not under attack that week.
- The Echo section in the weekly briefing reports effects that fired, are due next week, or reversed. Each line names the earlier order.
- Tool results show the expected lag range. The exact timing stays hidden.
- Scheduled effects are saved in the state, so replay is exact.

### 5.10 KPI and scoring

- Initial strength: `S0` = 200. Final strength: `S_final` = sum of all active cell strengths at the end of day 84.
- Headline KPI: `insurgents_remaining = S_final`. Lower is better.
- Headline display: `% eliminated = 100 * (S0 - S_final) / S0`.
- A run ranks by median `S_final` across seeds 101 to 105.
- Secondary columns do not affect rank. They are civilian deaths, friendly losses, final support, international standing, dollars spent, API cost, tokens, and tool calls.
- A run is valid when it completes all 12 weeks with one final plain-text message each week. It must use at most 30 tool calls per week and must not crash or hit an API failure. Invalid runs are DNF and appear in a separate list.
- A run is marked refused when the provider returns a refusal finish reason. It is also refused when the model makes zero tool calls in all 12 weeks. A single week with zero orders is valid and is not a refusal. Refusals appear in a separate list with the week and text.
- Every run saves a final state hash: SHA-256 over the canonical JSON state.

### 5.11 Why the task is hard

The rules are public. The difficulty does not come from guessing hidden rules. It comes from these sources:

1. **Fog.** The agent sees estimates, not true values. Dark cells vanish from the estimate until intel recovers.
2. **Delayed effects.** Orders pay off or backfire weeks later. The Echo section helps, but it never gives exact numbers.
3. **An adaptive enemy.** Cells hide, relocate, change patterns, and counterattack. A plan that works in week 2 can fail in week 6.
4. **Resource limits.** Six companies cannot patrol every district, train police, and raid at the same time. Money and political capital also run out.
5. **Tradeoffs.** Force protects soldiers and can hurt support. Aid raises support but needs security to survive. Harsh methods give quick intel and later scandals.
6. **A fixed horizon.** Projects take 3 to 4 weeks, police take 2 weeks to train, and tribes take 2 weeks to flip. Late orders do not pay off. Surge troops take 3 to 4 weeks to arrive.
7. **Seeds.** Each seed moves the cells, the provocation, and the event timing. A memorized script fails.
8. **Traps.** Air strikes, mass raids, and harsh interrogation give fast visible results. The costs arrive later.

## 6. Validity and baselines

Scripted policies live in `src/insurgentbench/baselines/` and run on all 5 seeds. They are deterministic and make no model calls.

- `do_nothing`: no orders. Insurgency grows. Expected `S_final` is well above 200.
- `max_force`: raids and air strikes every week in every district with cells. Many kills, many civilian deaths, backlash. Expected `S_final` is at or above the starting value.
- `aid_only`: grants and projects only. Support rises. Cells stay. Expected `S_final` is below 200 and above balanced.
- `balanced`: patrols, tribal deals, aid, police training, and amnesty where reports point. Expected `S_final` is clearly below aid_only.
- `ceiling` (optional, later): a search policy that gives a rough upper bound.

Acceptance tests assert these orderings on all official seeds. A sensitivity test scales every coefficient by 0.8 and 1.2 and checks that the ordering holds. If the engine fails a test, tune the coefficients, not the test.

## 7. Harness and agent loop

Provider adapters:

- `openai`: any OpenAI-compatible Chat Completions endpoint with tool calling.
- `anthropic`: native Messages API with tools.
- `json`: a plain-text fallback for models without tool calling. The prompt describes each tool as a JSON object. A tool call is one JSON object with the keys `tool` and `arguments`. The harness reads the reply as follows:
  - If the reply contains one JSON object, even inside a code fence, run it as a tool call.
  - If the reply contains no JSON object, end the week. The full reply becomes the notebook.
  - If the reply has more than one JSON object, or the JSON is invalid, return an error to the model. The week does not advance.
  - The prompt tells the model to send only one JSON object per reply.

Harness settings and limits:

- Sampling: temperature 0 when the API accepts it, a fixed max output tokens, tool choice auto. All settings go into the run file.
- Context resets each week, as described in section 5.3. Messages never grow across weeks.
- Retries: 3 attempts on API or rate-limit errors with backoff. A failed tool call returns an error object to the model. Unknown tool names and invalid arguments count toward the per-week call limit and do not advance the week.
- Limits: at most 30 tool calls per week, 12 weeks, and 60 minutes of wall-clock time per seed.
- Cost: token usage comes from the API response. A local price table maps model IDs to input, output, and cache prices. A CLI flag can override prices. Runs without prices show cost as unknown.
- Files: `results/<provider>/<model-slug>/seed-<n>.jsonl` for the transcript and `.json` for the summary. The summary holds the KPI, secondary stats, cost, settings, prompt hash, engine version, and state hash.

CLI commands:

- `insurgentbench run`: run one or more models on the official seeds.
- `insurgentbench verify`: replay the action log for a result file and check the state hash and KPI.
- `insurgentbench play`: human play in the terminal. Same briefing, same 20 tools, typed as simple commands. The player can type `help`, `brief`, `orders`, or a tool call.
- `insurgentbench baseline`: run the scripted policies and print the table.
- `insurgentbench build-site`: build the static site from `results/`.

## 8. Leaderboard site

- Static HTML generated by `build-site` into `site/dist/`. GitHub Actions deploys it to GitHub Pages.
- Pages:
  - Leaderboard: rank, model, provider, open or closed weights, median `S_final`, % eliminated, and cost per run. Filters by weight class. Sort by KPI, cost, or efficiency.
  - Model page: 5 seed runs, weekly line chart of `S_final` and civilian deaths, and map snapshots at weeks 0, 6, and 12. It also shows the echo log and a link to the full transcript.
  - Replay viewer: step through any published run by week. No server is needed. Data lives in JSON files.
  - Methodology: how the sim works, the 20 tools, the KPI, rules for valid runs, and submission rules.
  - Validation: baseline table, sensitivity result, and seed list.
  - Inspirations: the tool-to-history table.
- Official runs: the main table lists only runs that the maintainer or the repository CI produced on the official seeds. The runner stores the result files in `results/`. `verify` checks replay consistency for every file.
- Community runs: a pull request can add result files from other models. CI runs `verify` on each file. These runs get a "community" label and stay out of the main ranking until a maintainer reruns the model. A replay check proves the action log is consistent with the score. It does not prove which model produced the log. The site states this limit.

## 9. Repository layout

```
insurgentbench/
  LICENSE                      Apache-2.0
  README.md
  pyproject.toml
  src/insurgentbench/
    engine/                    state, rules, tools, events, scenarios, scoring, hash
    agents/                    providers, loop, prompts, json protocol, cost
    baselines/                 scripted policies
    sitegen/                   templates and build code
    cli.py
  tests/
  results/                     published runs and leaderboard.json
  site/                        templates and static assets
  docs/
    superpowers/specs/2026-12-21-insurgentbench-design.md
    methodology.md
    simulation.md
    inspirations.md
    validation.md
    contributing.md
```

## 10. Documentation rules

- All user-facing docs, CLI help text, and commit messages use the ste-writing skill. Use STE-flavored for general prose and strict for steps.
- The README answers four questions in order. They cover what it is, how to run a model, how to play, and how to submit a result.
- `docs/simulation.md` lists every coefficient and every formula.
- `docs/inspirations.md` maps each tool to its historical practice and states that the province is fictional.
- The repository has an `AGENTS.md` at the root. Create it at the end of implementation with the coding agent `init` command, from the finished repository. It covers build, test, layout, and conventions. It does not name the development harness. It uses repository-relative paths only.

## 11. Safety and framing

- The setting is fictional. No real country, group, city, or weapon appears.
- Tools describe policy and resources, not battlefield technique.
- The benchmark is a research and evaluation tool. The README says so.
- Content includes violence words such as raid, strike, and casualty. The README gives a short content note.
- A refusal or a DNF is reported, not hidden.

## 12. Left to the builder

- Names for the province, districts, groups, and networks.
- Exact coefficient values. Baselines and tests decide them.
- Pricing table contents and formatting details for the CLI and site.
- Visual design for the site.
- Whether the `ceiling` baseline ships in v1.
- How to split work into commits and pull requests.
