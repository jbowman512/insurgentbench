from dataclasses import dataclass, field

from .config import Coeffs, STARTING_BUDGET, STARTING_PC, STARTING_STANDING


def fresh_week_usage() -> dict:
    return {
        "isr_used": 0,
        "strikes_used": 0,
        "tool_calls": 0,
        "tool_points_used": 0,
        "brief_legislature_used": 0,
        "press_embed_used": 0,
        "information_operation_used": 0,
        "offer_amnesty_used": 0,
        "harsh_interrogation_by_district": {},
    }


@dataclass
class Company:
    id: str
    busy_until_day: int = 0


@dataclass
class Project:
    id: str
    district_id: str
    kind: str
    source: str
    started_day: int
    completes_day: int
    cost: int
    status: str = "building"


@dataclass
class Grudge:
    week: int
    district_id: str
    op_type: str
    expires_week: int


@dataclass
class Network:
    id: str
    name: str
    kind: str
    commander_quality: float
    funding: float
    sanctuary: float
    comms_tier: str
    grudge: list[Grudge] = field(default_factory=list)
    pending_retaliation_day: int | None = None
    commander_down_until_day: int = 0
    leader_exposed_until_day: int = 0
    used_mass_casualty: bool = False


@dataclass
class Cell:
    id: str
    network_id: str
    district_id: str
    strength: int
    funding: float
    leader_quality: float
    safe_houses: int
    activity: float
    morale: float = 0.6
    mode: str = "active"
    dark_until_day: int = 0
    last_hit_week: int = -99
    last_moved_week: int = 0


@dataclass
class District:
    id: str
    name: str
    row: int
    col: int
    terrain: str
    majority_group: str
    population: int
    economy: float
    support: float
    grievance: float
    police: float
    admin_presence: float
    intel: float
    isr_until_day: int = 0
    checkpoint: bool = False
    wall: bool = False
    tribal_deal: str = "none"
    tribal_deal_next_payment_day: int = 0
    tribal_missed_payments: int = 0
    last_raid_week: int = -99
    incident_week: int = -1
    press_embed: bool = False


@dataclass
class ScheduledEffect:
    due_day: int
    source: str
    source_week: int
    kind: str
    district_id: str | None = None
    payload: dict = field(default_factory=dict)
    status: str = "pending"
    visible: bool = True


@dataclass
class BlackSwanEvent:
    card_id: str
    category: str
    polarity: str
    due_day: int
    target_district: str | None = None
    outcome: str | None = None
    bonus_kind: str | None = None
    bonus_target: str | None = None
    bonus_amount: float | None = None


@dataclass
class PlannedAttack:
    day: int
    cell_id: str
    network_id: str
    district_id: str
    attack_type: str
    target_kind: str
    project_id: str | None = None
    is_counterattack: bool = False
    source_week: int = 0


@dataclass
class Order:
    tool: str
    args: dict
    week: int
    district_id: str | None = None


@dataclass
class EchoEntry:
    day: int
    week: int
    text: str


@dataclass
class AuditEntry:
    week: int
    day: int
    check: str
    entity_id: str
    chance: float
    roll: float
    success: bool


@dataclass
class Stats:
    civilian_deaths: int = 0
    friendly_deaths: int = 0
    fighters_killed: int = 0
    fighters_captured: int = 0
    fighters_recruited: int = 0
    fighters_demobilized: int = 0
    attacks_total: int = 0
    aid_spent: int = 0


@dataclass
class GameState:
    seed: int
    coeffs: Coeffs = field(default_factory=Coeffs)
    day: int = 1
    week: int = 1
    finished: bool = False
    budget: int = STARTING_BUDGET
    political_capital: float = STARTING_PC
    standing: float = STARTING_STANDING
    attitudes: dict = field(
        default_factory=lambda: {
            "coalition": 50.0,
            "neighbor": 50.0,
            "donors": 50.0,
            "press": 50.0,
        }
    )
    companies: list[Company] = field(default_factory=list)
    districts: dict[str, District] = field(default_factory=dict)
    networks: dict[str, Network] = field(default_factory=dict)
    cells: dict[str, Cell] = field(default_factory=dict)
    projects: list[Project] = field(default_factory=list)
    scheduled: list[ScheduledEffect] = field(default_factory=list)
    black_swan_events: list[BlackSwanEvent] = field(default_factory=list)
    planned_attacks: list[PlannedAttack] = field(default_factory=list)
    order_queue: list[Order] = field(default_factory=list)
    week_usage: dict = field(default_factory=fresh_week_usage)
    tool_points_total: int = 0
    last_patrols: dict[str, dict[str, int]] = field(default_factory=dict)
    stats: Stats = field(default_factory=Stats)
    echo_log: list[EchoEntry] = field(default_factory=list)
    audit_log: list[AuditEntry] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)
    snapshots: list[dict] = field(default_factory=list)
    report_history: list[str] = field(default_factory=list)
    notebook: str = ""
    detainees: list[dict] = field(default_factory=list)
    legislature_briefed_weeks: list[int] = field(default_factory=list)
    court_donors_weeks: list[int] = field(default_factory=list)
    review_failed: bool = False
    pressure_neighbor_succeeded: bool = False
    observers_start_day: int = 0
    observers_until_day: int = 0
    foreign_funding_boost_until_day: int = 0
    foreign_funding_boost_multiplier: float = 1.2
    surge_companies_arrived: int = 0
    failed: bool = False
    failure_detail: str | None = None
    low_standing_weeks: int = 0
    hostile_district_weeks: int = 0
    mass_casualty_succeeded: bool = False
