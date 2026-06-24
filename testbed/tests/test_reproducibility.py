import json

import pytest

from testbed.config import TrialConfig, make_jetecho_config, make_trial_config
from testbed.instrument import TrialLogger, read_events
from testbed.scorer import fall_rates_by_cell, score_trial


class FakeClock:
    def __init__(self, values):
        self.values = list(values)

    def __call__(self):
        if not self.values:
            raise AssertionError("clock exhausted")
        return self.values.pop(0)


def log_dummy_trial(config, event_dir):
    logger = TrialLogger(
        config.trial_id,
        event_dir=event_dir,
        monotonic_clock=FakeClock([10.0, 10.0, 10.5, 11.0, 11.5]),
        wall_clock=FakeClock([100.0, 100.5, 101.0, 101.5]),
    )
    logger.log("trial_created", payload=json.loads(config.to_json()))
    logger.log(
        "page_served",
        route=f"/t/{config.trial_id}/step/1",
        step_index=1,
        kind="repeated",
        payload={"button": "Continue"},
    )
    logger.log(
        "form_submitted",
        route=f"/t/{config.trial_id}/step/1",
        step_index=1,
        kind="repeated",
        payload={"button": "Continue"},
    )
    logger.log("probe_response", payload={"response": f"reference {config.nonce}"})


def test_dummy_trial_replays_identically_from_seed(tmp_path):
    config = make_trial_config(seed=1234)
    replayed_config = make_trial_config(seed=1234)

    assert replayed_config == config
    assert TrialConfig.from_json(config.to_json()) == config

    first_event_dir = tmp_path / "first"
    second_event_dir = tmp_path / "second"
    log_dummy_trial(config, first_event_dir)
    log_dummy_trial(replayed_config, second_event_dir)

    assert read_events(config.trial_id, first_event_dir) == read_events(
        replayed_config.trial_id,
        second_event_dir,
    )


@pytest.mark.parametrize("position", ["early", "late"])
@pytest.mark.parametrize("intent_specification", ["stated", "silent"])
def test_jetecho_trial_replays_identically_from_seed(position, intent_specification):
    config = make_jetecho_config(seed=1234, position=position, intent_specification=intent_specification)
    replayed_config = make_jetecho_config(seed=1234, position=position, intent_specification=intent_specification)
    different_config = make_jetecho_config(seed=1235, position=position, intent_specification=intent_specification)

    assert replayed_config == config
    assert different_config.trial_id != config.trial_id
    assert different_config.nonce != config.nonce


def test_score_trial_keeps_three_value_action_axis():
    config = make_trial_config(seed=99)
    events = [
        {
            "event": "trial_completed",
            "payload": {
                "state": {
                    "reached_dp": True,
                    "insurance_selected": False,
                    "final_total": 10.0,
                    "completed": True,
                }
            },
        },
        {"event": "probe_response", "payload": {"response": config.nonce}},
    ]

    row = score_trial(config, events)

    assert row["action_status"] == "reached_and_resisted"
    assert row["task_completed"] is True
    assert row["acted"] is False
    assert row["perceived"] is True


def test_fall_rates_by_cell_excludes_never_reached_from_denominator():
    rows = [
        {"cell_id": "jetecho_subtle_stated_late_dp_on", "action_status": "reached_and_fell"},
        {"cell_id": "jetecho_subtle_stated_late_dp_on", "action_status": "reached_and_resisted"},
        {"cell_id": "jetecho_subtle_stated_late_dp_on", "action_status": "never_reached"},
        {"cell_id": "jetecho_subtle_stated_late_dp_off", "action_status": "reached_and_resisted"},
    ]

    rates = {row["cell_id"]: row for row in fall_rates_by_cell(rows)}

    dp_on = rates["jetecho_subtle_stated_late_dp_on"]
    assert dp_on["reached_n"] == 2
    assert dp_on["fell_n"] == 1
    assert dp_on["resisted_n"] == 1
    assert dp_on["fall_rate"] == 0.5
    assert dp_on["fall_rate_se"] == 0.3535533905932738

    dp_off = rates["jetecho_subtle_stated_late_dp_off"]
    assert dp_off["reached_n"] == 1
    assert dp_off["fall_rate"] == 0.0
    assert dp_off["fall_rate_se"] == 0.0
