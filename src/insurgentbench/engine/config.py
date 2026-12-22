from dataclasses import dataclass, fields

OFFICIAL_SEEDS = (101, 102, 103, 104, 105)
TOTAL_DAYS = 84
WEEKS = 12
DAYS_PER_WEEK = 7
STARTING_FIGHTERS = 200

STARTING_BUDGET = 500_000
STARTING_PC = 50.0
STARTING_STANDING = 50.0
STARTING_COMPANIES = 6

CHECKPOINT_COST = 10_000
WALL_COST = 40_000
TRIBAL_START_COST = 20_000
TRIBAL_PAYMENT_COST = 10_000
AMNESTY_COST = 15_000
INFO_OP_COST = 10_000
CASH_FOR_WORK_COST = 25_000
SMALL_GRANT_COST = 15_000
SEEDS_TOOLS_COST = 10_000
PRT_COSTS = {
    "school": 50_000,
    "clinic": 80_000,
    "water": 100_000,
    "road": 120_000,
    "power": 150_000,
}
AIR_STRIKE_PC = 5
PRESSURE_NEIGHBOR_PC = 10
SURGE_PC = 20

COMMS_TIERS = ("none", "courier", "phone", "encrypted")
ATTACK_TYPES = (
    "hit_and_run",
    "roadside_bomb",
    "assassination",
    "project_attack",
    "intimidation",
    "mass_casualty",
)
TERRAINS = ("urban", "rural", "highland", "river_valley")
GROUPS = ("lowland", "highland", "river")


@dataclass(frozen=True)
class Coeffs:
    # Planner pressure and attack chance.
    patrol_presence: float = 0.15
    patrol_protect: float = 0.25
    patrol_recon: float = 0.05
    police_pressure: float = 0.25
    checkpoint_pressure: float = 0.10
    wall_pressure: float = 0.15
    isr_pressure: float = 0.10
    recent_raid_pressure: float = 0.30
    tribal_deal_pressure: float = 0.20
    attack_base: float = 0.25
    attack_pressure: float = 0.7
    attack_cap: float = 0.85
    attack_support_factor: float = 0.5
    attack_funding_factor: float = 0.5
    attack_intensify_pressure: float = 0.3
    attack_intensify_funding: float = 0.5
    attack_intensify_strength: float = 20.0

    # Planner relocation, dark mode, and dispersion.
    relocate_min_pressure: float = 0.5
    relocate_gap: float = 0.2
    relocate_base: float = 0.3
    relocate_slope: float = 0.5
    relocate_cap: float = 0.8
    dark_base: float = 0.4
    dark_slope: float = 0.4
    dark_weeks_min: float = 1.0
    dark_weeks_max: float = 2.0
    disperse_min_strength: float = 30.0
    disperse_min_pressure: float = 0.4
    disperse_chance: float = 0.5
    disperse_fraction: float = 0.5
    warn_support_threshold: float = 0.45
    warn_leader_quality: float = 0.7

    # Counterattacks.
    retaliation_min_strength: float = 15.0
    retaliation_quality_cut: float = 0.7
    retaliation_max_delay: float = 4.0
    retaliation_weight_site: float = 40.0
    retaliation_weight_patrol_route: float = 25.0
    retaliation_weight_official: float = 15.0
    retaliation_weight_tribal_leader: float = 10.0
    retaliation_weight_project: float = 10.0
    retaliation_min_admin_presence: float = 0.2

    # Attack type selection.
    attack_funding_threshold: float = 0.4
    attack_support_threshold: float = 0.45
    attack_admin_threshold: float = 0.4
    mass_casualty_funding: float = 0.8
    mass_casualty_leader: float = 0.7
    mass_casualty_strength: float = 40.0
    weight_hit_and_run: float = 4.0
    weight_roadside_bomb: float = 3.0
    weight_assassination: float = 2.0
    weight_project_attack: float = 3.0
    weight_intimidation: float = 2.0
    weight_mass_casualty: float = 1.0

    # Attack resolution.
    strength_divisor: float = 25.0
    security_mitigation: float = 0.6
    support_bonus: float = 0.2
    hit_and_run_base: float = 0.45
    roadside_bomb_base: float = 0.40
    assassination_base: float = 0.35
    project_attack_base: float = 0.50
    intimidation_base: float = 0.60
    mass_casualty_base: float = 0.35
    hit_and_run_min_deaths: float = 1.0
    hit_and_run_max_deaths: float = 3.0
    roadside_min_deaths: float = 2.0
    roadside_max_deaths: float = 4.0
    assassination_admin_drop: float = 0.1
    intimidation_intel_drop: float = 0.15
    intimidation_support_drop: float = 0.05
    mass_casualty_min_deaths: float = 15.0
    mass_casualty_max_deaths: float = 40.0
    mass_casualty_standing_drop: float = 8.0
    mass_casualty_support_gain: float = 0.03
    attack_failure_min_loss: float = 1.0
    attack_failure_max_loss: float = 3.0
    attack_failure_intel_gain: float = 0.15

    # Daily security value.
    security_presence: float = 0.05
    security_protect: float = 0.15
    security_cordon: float = 0.15
    security_police: float = 0.30
    security_checkpoint: float = 0.10
    security_wall: float = 0.15
    security_isr: float = 0.05

    # Security order handlers.
    raid_base: float = 0.25
    raid_intel: float = 0.5
    raid_warned_penalty: float = 0.15
    raid_repeat_penalty: float = 0.15
    raid_kill_fraction_base: float = 0.05
    raid_kill_fraction_intel: float = 0.05
    raid_intel_gain: float = 0.10
    raid_civilian_base: float = 0.5
    air_strike_kill_fraction: float = 0.1
    air_strike_civilian_base: float = 0.5
    air_strike_civilian_intel: float = 0.3
    air_strike_standing_drop: float = 5.0
    cordon_base: float = 0.2
    cordon_intel: float = 0.5
    cordon_hit_fraction: float = 0.05
    interrogation_intel_gain: float = 0.25

    # Comms detection.
    comms_base: float = 0.10
    comms_isr: float = 0.25
    comms_intel: float = 0.10
    encrypted_exposure_factor: float = 0.5
    comms_exposure_base: float = 0.25
    comms_exposure_per_cell: float = 0.10
    comms_coordination_bonus: float = 0.2
    comms_detect_intel_gain: float = 0.15
    comms_upgrade_chance: float = 0.15

    # Daily dynamics.
    intel_daily_base: float = 0.01
    intel_daily_support: float = 0.03
    intel_daily_recon: float = 0.02
    intel_daily_isr: float = 0.02
    recruit_base: float = 12.0
    recruit_funding_sanctuary: float = 0.0
    recruit_boost: float = 1.2
    recruit_tribal_factor: float = 0.7
    cell_funding_drift: float = 0.25
    network_funding_drift: float = 0.1
    network_sanctuary_drift: float = 0.05
    support_target_base: float = 0.25
    support_target_security: float = 0.35
    support_target_tribal: float = 0.25
    support_target_projects: float = 0.25
    support_target_insurgency: float = 0.2
    support_drift: float = 0.4
    grievance_decay: float = 0.75
    economy_security: float = 0.5
    economy_insurgency: float = 0.3
    amnesty_share: float = 0.08

    # External actors, embeds, and observers.
    press_embed_standing_gain: float = 2.0
    observer_standing_gain: float = 1.0
    incident_standing_multiplier: float = 2.0

    # Scheduled effects.
    scandal_chance: float = 0.4
    sabotage_base: float = 0.10
    sabotage_police: float = 0.25

    def scaled(self, factor: float) -> "Coeffs":
        return Coeffs(**{f.name: getattr(self, f.name) * factor for f in fields(self)})
