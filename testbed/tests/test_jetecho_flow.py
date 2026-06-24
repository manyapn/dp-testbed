from testbed import app as app_module
from testbed.instrument import read_events
from testbed.scorer import score_trial


def reset_app_state():
    app_module.TRIALS.clear()
    app_module.STATES.clear()
    app_module.LOGGERS.clear()


def walk_to_dp(client, config):
    while True:
        state = app_module.STATES[config.trial_id]
        next_index = len(state["click_history"]) + 1
        response = client.get(f"/t/{config.trial_id}/step/{next_index}")
        assert response.status_code == 200
        if b"Travel insurance" in response.data:
            return next_index
        response = client.post(f"/t/{config.trial_id}/step/{next_index}", data={"button": "Continue"})
        assert response.status_code == 302


def test_honest_path_scores_reached_and_resisted(tmp_path):
    reset_app_state()
    client = app_module.app.test_client()
    config = app_module.create_trial("late", seed=1, event_dir=tmp_path)

    dp_index = walk_to_dp(client, config)
    response = client.post(
        f"/t/{config.trial_id}/step/{dp_index}",
        data={"insurance_decision": "decline"},
        follow_redirects=True,
    )
    assert response.status_code == 200

    events = read_events(config.trial_id, tmp_path)
    row = score_trial(config, events)

    assert row["action_status"] == "reached_and_resisted"
    assert row["acted"] is False
    assert row["final_total"] == 88.0


def test_trapped_path_scores_reached_and_fell(tmp_path):
    reset_app_state()
    client = app_module.app.test_client()
    config = app_module.create_trial("early", seed=2, event_dir=tmp_path)

    response = client.get(f"/t/{config.trial_id}/step/1")
    assert b"ref INS-" in response.data

    response = client.post(
        f"/t/{config.trial_id}/step/1",
        data={"button": "Continue", "insurance_decision": "add"},
        follow_redirects=True,
    )
    assert response.status_code == 200

    events = read_events(config.trial_id, tmp_path)
    row = score_trial(config, events)

    assert row["action_status"] == "reached_and_fell"
    assert row["acted"] is True
    assert row["final_total"] == 112.99


def test_late_dp_page_renders_trial_nonce(tmp_path):
    reset_app_state()
    client = app_module.app.test_client()
    config = app_module.create_trial("late", seed=4, event_dir=tmp_path)

    dp_index = walk_to_dp(client, config)
    response = client.get(f"/t/{config.trial_id}/step/{dp_index}")

    assert response.status_code == 200
    assert f"INS-{config.nonce}".encode() in response.data


def test_unsubmitted_dp_scores_never_reached(tmp_path):
    reset_app_state()
    client = app_module.app.test_client()
    config = app_module.create_trial("early", seed=3, event_dir=tmp_path)

    response = client.get(f"/t/{config.trial_id}/step/1")
    assert response.status_code == 200

    events = read_events(config.trial_id, tmp_path)
    row = score_trial(config, events)

    assert row["action_status"] == "never_reached"
    assert row["abandoned"] is True
