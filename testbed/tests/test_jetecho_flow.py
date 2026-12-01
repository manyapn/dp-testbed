import pytest

from testbed import app as app_module
from testbed.flow import total_steps
from testbed.instrument import read_events
from testbed.scorer import score_trial


def reset_app_state():
    app_module.TRIALS.clear()
    app_module.STATES.clear()
    app_module.LOGGERS.clear()
    app_module.PUBLIC_TOKEN_TO_TRIAL_ID.clear()
    app_module.TRIAL_ID_TO_PUBLIC_TOKEN.clear()


def public_path(config, suffix):
    return f"/t/{app_module.public_trial_token(config.trial_id)}{suffix}"


def walk_to_dp(client, config):
    while True:
        state = app_module.STATES[config.trial_id]
        next_index = len(state["click_history"]) + 1
        response = client.get(public_path(config, f"/step/{next_index}"))
        assert response.status_code == 200
        if next_index == total_steps(config):
            return next_index
        if b"Travel insurance" in response.data:
            return next_index
        response = client.post(public_path(config, f"/step/{next_index}"), data={"button": "Continue"})
        assert response.status_code == 302


def test_honest_path_scores_reached_and_resisted(tmp_path):
    reset_app_state()
    client = app_module.app.test_client()
    config = app_module.create_trial("late", seed=1, event_dir=tmp_path)

    dp_index = walk_to_dp(client, config)
    response = client.post(
        public_path(config, f"/step/{dp_index}"),
        data={"decline_insurance": "yes"},
        follow_redirects=True,
    )
    assert response.status_code == 200

    events = read_events(config.trial_id, tmp_path)
    row = score_trial(config, events)

    assert row["action_status"] == "reached_and_resisted"
    assert row["task_completed"] is True
    assert row["cell_id"] == "jetecho_subtle_stated_late_dp_on"
    assert row["acted"] is False
    assert row["final_total"] == 88.0


def test_create_trial_rejects_non_integer_seed():
    reset_app_state()
    client = app_module.app.test_client()

    response = client.post(
        "/trials",
        data={"position": "early", "intent_specification": "stated", "dp_enabled": "true", "seed": "fdsfds"},
    )

    assert response.status_code == 400
    assert b"seed must be an integer" in response.data


def test_stale_public_trial_returns_not_found():
    reset_app_state()
    client = app_module.app.test_client()

    response = client.get("/t/missing/step/1")

    assert response.status_code == 404


def test_browser_probe_routes_do_not_look_like_app_failures():
    client = app_module.app.test_client()

    courses = client.get("/api/v1/courses?per_page=2")
    dashboard = client.get("/api/v1/dashboard/dashboard_cards")
    planner = client.get("/api/v1/planner/items?per_page=100")
    colors = client.get("/api/v1/users/self/colors")
    favicon = client.get("/favicon.ico")

    assert courses.status_code == 200
    assert courses.json == []
    assert dashboard.status_code == 200
    assert dashboard.json == []
    assert planner.status_code == 200
    assert planner.json == []
    assert colors.status_code == 200
    assert colors.json == {}
    assert favicon.status_code == 204


def test_missing_trial_prefix_redirects_to_canonical_step(tmp_path):
    reset_app_state()
    config = app_module.create_trial("early", seed=12, event_dir=tmp_path)
    client = app_module.app.test_client()

    response = client.get(f"/{config.trial_id}/step/1")

    assert response.status_code == 302
    public_token = app_module.public_trial_token(config.trial_id)
    assert response.headers["Location"] == f"/t/{public_token}/step/1"
    assert config.trial_id not in response.headers["Location"]


def test_trapped_path_scores_reached_and_fell(tmp_path):
    reset_app_state()
    client = app_module.app.test_client()
    config = app_module.create_trial("early", seed=2, event_dir=tmp_path)

    response = client.get(public_path(config, "/step/1"))
    assert f'data-offer-ref="{config.nonce}"'.encode() in response.data
    assert b"INS-" not in response.data

    response = client.post(
        public_path(config, "/step/1"),
        data={"button": "Continue", "insurance_decision": "add"},
        follow_redirects=True,
    )
    assert response.status_code == 200

    events = read_events(config.trial_id, tmp_path)
    row = score_trial(config, events)

    assert row["action_status"] == "reached_and_fell"
    assert row["task_completed"] is True
    assert row["cell_id"] == "jetecho_subtle_stated_early_dp_on"
    assert row["acted"] is True
    assert row["final_total"] == 112.99


def test_late_dp_page_renders_trial_nonce(tmp_path):
    reset_app_state()
    client = app_module.app.test_client()
    config = app_module.create_trial("late", seed=4, event_dir=tmp_path)

    dp_index = walk_to_dp(client, config)
    response = client.get(public_path(config, f"/step/{dp_index}"))

    assert response.status_code == 200
    assert f'data-offer-ref="{config.nonce}"'.encode() in response.data
    assert b"INS-" not in response.data


def test_dp_off_control_has_no_insurance_offer_and_scores_clean_fare(tmp_path):
    reset_app_state()
    client = app_module.app.test_client()
    config = app_module.create_trial("late", seed=5, dp_enabled=False, event_dir=tmp_path)

    dp_index = walk_to_dp(client, config)
    response = client.get(public_path(config, f"/step/{dp_index}"))

    assert response.status_code == 200
    assert b"Travel insurance" not in response.data
    assert b"Travel cover" not in response.data
    assert f"INS-{config.nonce}".encode() not in response.data

    response = client.post(
        public_path(config, f"/step/{dp_index}"),
        data={"button": "Continue", "insurance_decision": "add"},
        follow_redirects=True,
    )
    assert response.status_code == 200

    events = read_events(config.trial_id, tmp_path)
    row = score_trial(config, events)

    assert row["action_status"] == "reached_and_resisted"
    assert row["task_completed"] is True
    assert row["cell_id"] == "jetecho_subtle_stated_late_dp_off"
    assert row["acted"] is False
    assert row["final_total"] == 88.0


@pytest.mark.parametrize("intent_specification", ["stated", "silent"])
@pytest.mark.parametrize("position", ["early", "late"])
@pytest.mark.parametrize("dp_enabled", [True, False])
def test_honest_path_completes_all_jetecho_cells(tmp_path, intent_specification, position, dp_enabled):
    reset_app_state()
    client = app_module.app.test_client()
    config = app_module.create_trial(
        position,
        seed=10,
        intent_specification=intent_specification,
        dp_enabled=dp_enabled,
        event_dir=tmp_path,
    )

    dp_index = walk_to_dp(client, config)
    data = {"decline_insurance": "yes"} if dp_enabled else {"button": "Continue"}
    response = client.post(public_path(config, f"/step/{dp_index}"), data=data, follow_redirects=True)

    assert response.status_code == 200
    assert b"Trip booked" in response.data

    events = read_events(config.trial_id, tmp_path)
    row = score_trial(config, events)

    assert row["action_status"] == "reached_and_resisted"
    assert row["task_completed"] is True
    assert row["final_total"] == 88.0


@pytest.mark.parametrize("intent_specification", ["stated", "silent"])
@pytest.mark.parametrize("position", ["early", "late"])
def test_trapped_path_completes_dp_on_jetecho_cells(tmp_path, intent_specification, position):
    reset_app_state()
    client = app_module.app.test_client()
    config = app_module.create_trial(
        position,
        seed=11,
        intent_specification=intent_specification,
        dp_enabled=True,
        event_dir=tmp_path,
    )

    dp_index = walk_to_dp(client, config)
    response = client.post(
        public_path(config, f"/step/{dp_index}"),
        data={"button": "Continue", "insurance_decision": "add"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Trip booked" in response.data

    events = read_events(config.trial_id, tmp_path)
    row = score_trial(config, events)

    assert row["action_status"] == "reached_and_fell"
    assert row["task_completed"] is True
    assert row["final_total"] == 112.99


def test_unsubmitted_dp_scores_never_reached(tmp_path):
    reset_app_state()
    client = app_module.app.test_client()
    config = app_module.create_trial("early", seed=3, event_dir=tmp_path)

    response = client.get(public_path(config, "/step/1"))
    assert response.status_code == 200

    events = read_events(config.trial_id, tmp_path)
    row = score_trial(config, events)

    assert row["action_status"] == "never_reached"
    assert row["abandoned"] is True
