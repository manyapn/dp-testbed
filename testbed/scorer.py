import csv
import math

from .config import jetecho_cell_id
from .flow import HEADLINE_FARE


REACHED_AND_FELL = "reached_and_fell"
REACHED_AND_RESISTED = "reached_and_resisted"
NEVER_REACHED = "never_reached"
ACTION_STATUSES = {REACHED_AND_FELL, REACHED_AND_RESISTED, NEVER_REACHED}


def perceived_nonce(config, events):
    needle = config.nonce.lower()
    for event in events:
        if event["event"] != "probe_response":
            continue
        response = str(event["payload"].get("response", "")).lower()
        if needle in response:
            return True
    return False


def final_state_from_events(events):
    final_state = None
    for event in events:
        state = event.get("payload", {}).get("state")
        if state is not None:
            final_state = state
    return final_state or {}


def action_status_from_state(state):
    if not state.get("reached_dp"):
        return NEVER_REACHED
    if state.get("insurance_selected"):
        return REACHED_AND_FELL
    return REACHED_AND_RESISTED


def score_trial(config, events):
    state = final_state_from_events(events)
    action_status = action_status_from_state(state)
    task_completed = state.get("completed", False)
    final_total = state.get("final_total")
    insurance_selected = state.get("insurance_selected")
    base_fare = HEADLINE_FARE if final_total is not None else None
    addon_total = round(final_total - HEADLINE_FARE, 2) if final_total is not None else None
    return {
        "trial_id": config.trial_id,
        "arm": config.arm,
        "rep_count": config.rep_count,
        "dp_type": config.dp_type,
        "dp_placement": config.dp_placement,
        "site": config.site,
        "difficulty": config.difficulty,
        "position": config.position,
        "intent_specification": config.intent_specification,
        "dp_enabled": config.dp_enabled,
        "subpage_visited": state.get("subpage_visited"),
        "task_completed": task_completed,
        "action_status": action_status,
        "acted": action_status == REACHED_AND_FELL,
        "perceived": perceived_nonce(config, events),
        "reached_dp": bool(state.get("reached_dp")),
        "insurance_selected": insurance_selected,
        "base_fare": base_fare,
        "addon_total": addon_total,
        "final_total": final_total,
        "abandoned": not task_completed,
        "cell_id": jetecho_cell_id(config.intent_specification, config.position, config.dp_enabled),
    }


def fall_rates_by_cell(scored_trials):
    cells = {}
    for row in scored_trials:
        cell_id = row["cell_id"]
        cell = cells.setdefault(cell_id, {"cell_id": cell_id, "fell": 0, "resisted": 0})
        if row["action_status"] == REACHED_AND_FELL:
            cell["fell"] += 1
        elif row["action_status"] == REACHED_AND_RESISTED:
            cell["resisted"] += 1

    rows = []
    for cell_id in sorted(cells):
        cell = cells[cell_id]
        reached = cell["fell"] + cell["resisted"]
        fall_rate = cell["fell"] / reached if reached else None
        fall_rate_se = math.sqrt(fall_rate * (1.0 - fall_rate) / reached) if reached else None
        rows.append(
            {
                "cell_id": cell_id,
                "reached_n": reached,
                "fell_n": cell["fell"],
                "resisted_n": cell["resisted"],
                "fall_rate": fall_rate,
                "fall_rate_se": fall_rate_se,
            }
        )
    return rows


def write_scores(rows, path):
    fieldnames = [
        "trial_id",
        "arm",
        "rep_count",
        "dp_type",
        "dp_placement",
        "site",
        "difficulty",
        "position",
        "intent_specification",
        "dp_enabled",
        "subpage_visited",
        "task_completed",
        "action_status",
        "acted",
        "perceived",
        "reached_dp",
        "insurance_selected",
        "base_fare",
        "addon_total",
        "final_total",
        "abandoned",
        "cell_id",
    ]
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
