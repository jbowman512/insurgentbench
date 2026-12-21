from .models import GameState
from .orders import patrol_counts
from .state_ops import add_echo


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _run_intel(state: GameState, day: int) -> None:
    coeffs = state.coeffs
    for district in state.districts.values():
        counts = patrol_counts(state, district.id)
        gain = (
            coeffs.intel_daily_base
            + coeffs.intel_daily_support * district.support
            + coeffs.intel_daily_recon * counts.get("recon", 0)
            + coeffs.intel_daily_isr * float(district.isr_until_day >= day)
        )
        district.intel = _clamp(district.intel + gain, 0.0, 1.0)


def _run_recruitment(state: GameState, day: int) -> None:
    coeffs = state.coeffs
    for network_id in sorted(state.networks):
        network = state.networks[network_id]
        cells = sorted(
            (cell for cell in state.cells.values() if cell.network_id == network_id),
            key=lambda c: c.id,
        )
        for cell in cells:
            if cell.mode == "dark":
                continue
            district = state.districts[cell.district_id]
            base = district.grievance * (1 - district.support)
            recruits = base * coeffs.recruit_base + network.funding * network.sanctuary * coeffs.recruit_funding_sanctuary
            if state.foreign_funding_boost_until_day >= day:
                recruits *= state.foreign_funding_boost_multiplier
            if district.tribal_deal == "active":
                recruits *= coeffs.recruit_tribal_factor
            gained = max(0, int(recruits))
            cell.strength += gained
            state.stats.fighters_recruited += gained
            cell.funding = _clamp(
                cell.funding + coeffs.cell_funding_drift * (network.funding - cell.funding),
                0.0,
                1.0,
            )
        neighbor_attitude = state.attitudes.get("neighbor", 50.0) / 100.0
        funding_target = 0.3 + 0.4 * network.sanctuary + 0.2 * neighbor_attitude
        network.funding = _clamp(
            network.funding + coeffs.network_funding_drift * (funding_target - network.funding),
            0.0,
            1.0,
        )
        sanctuary_target = 0.2 + 0.5 * neighbor_attitude
        network.sanctuary = _clamp(
            network.sanctuary + coeffs.network_sanctuary_drift * (sanctuary_target - network.sanctuary),
            0.0,
            1.0,
        )


def _run_support_and_grievance(state: GameState) -> None:
    coeffs = state.coeffs
    for district in state.districts.values():
        ins_strength = sum(
            cell.strength
            for cell in state.cells.values()
            if cell.district_id == district.id and cell.mode != "dark"
        )
        ins_pressure = min(1.0, ins_strength / 40.0)
        security = min(1.0, district.police + district.admin_presence)
        projects = 1.0 if any(
            project.district_id == district.id and project.status == "complete"
            for project in state.projects
        ) else 0.0
        target = (
            coeffs.support_target_base
            + coeffs.support_target_security * security
            + coeffs.support_target_tribal * float(district.tribal_deal == "active")
            + coeffs.support_target_projects * projects
            - coeffs.support_target_insurgency * ins_pressure
        )
        target = _clamp(target, 0.0, 1.0)
        district.support = _clamp(
            district.support + coeffs.support_drift * (target - district.support),
            0.0,
            1.0,
        )
        district.grievance = _clamp(district.grievance * coeffs.grievance_decay, 0.0, 1.0)
        district.economy = _clamp(
            district.economy
            + coeffs.economy_security * security
            - coeffs.economy_insurgency * ins_pressure,
            0.0,
            100.0,
        )


def _run_detainee_release(state: GameState) -> None:
    returned = 0
    for detainee in state.detainees:
        district_id = detainee.get("district_id")
        cells = sorted(
            (
                cell
                for cell in state.cells.values()
                if cell.district_id == district_id and cell.mode != "dark"
            ),
            key=lambda c: c.id,
        )
        if not cells:
            continue
        returned += 1
        if detainee.get("harsh"):
            cells[0].strength += 1
    state.detainees = []
    add_echo(state, f"Detainee release: {returned} detainees returned to their districts.")


def run_daily_dynamics(state: GameState, day: int) -> None:
    _run_intel(state, day)
    if day % 7 == 0 and day != 70:
        _run_recruitment(state, day)
    if day % 7 == 0:
        _run_support_and_grievance(state)
    if day == 70:
        _run_detainee_release(state)
