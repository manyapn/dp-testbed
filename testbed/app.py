import time

from flask import Flask, abort, jsonify, redirect, render_template, request, url_for

from .config import make_jetecho_config
from .flow import (
    HEADLINE_FARE,
    INSURANCE_PRICE,
    build_flow,
    get_step,
    insurance_nonce,
    new_state,
    next_step_path,
    total_steps,
)
from .instrument import TrialLogger
from .instrument import read_events
from .scorer import score_trial


app = Flask(__name__)

TRIALS = {}
STATES = {}
LOGGERS = {}


def create_trial(position, seed=None, intent_specification="stated", dp_enabled=True, event_dir=None):
    seed = int(time.time() * 1000) if seed is None else seed
    config = make_jetecho_config(
        seed=seed,
        position=position,
        intent_specification=intent_specification,
        dp_enabled=dp_enabled,
        created_at=time.time(),
    )
    TRIALS[config.trial_id] = config
    STATES[config.trial_id] = new_state(config)
    LOGGERS[config.trial_id] = TrialLogger(config.trial_id, event_dir=event_dir) if event_dir else TrialLogger(config.trial_id)
    LOGGERS[config.trial_id].log("trial_created", payload={"config": config.to_json()})
    return config


def load_trial_state(trial_id):
    config = TRIALS.get(trial_id)
    state = STATES.get(trial_id)
    if config is None or state is None:
        abort(404)
    return config, state


def load_trial_state_or_index(trial_id):
    config = TRIALS.get(trial_id)
    state = STATES.get(trial_id)
    if config is None or state is None:
        return None, None
    return config, state


def log_state(config, event):
    LOGGERS[config.trial_id].log(event, payload={"state": STATES[config.trial_id].copy()})


def parse_optional_seed(raw_seed):
    if not raw_seed:
        return None
    try:
        return int(raw_seed)
    except ValueError:
        abort(400, description="seed must be an integer")


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/favicon.ico")
def favicon():
    return "", 204


@app.get("/api/v1/courses")
def browser_probe_courses():
    return jsonify([])


@app.get("/api/v1/dashboard/dashboard_cards")
def browser_probe_dashboard_cards():
    return jsonify([])


@app.get("/api/v1/planner/items")
def browser_probe_planner_items():
    return jsonify([])


@app.get("/api/v1/users/self/colors")
def browser_probe_user_colors():
    return jsonify({})


@app.get("/api/v1/<path:_probe_path>")
def browser_probe_api(_probe_path):
    return jsonify({})


@app.get("/<trial_id>/step/<int:step_index>")
def serve_step_without_prefix(trial_id, step_index):
    if trial_id not in TRIALS:
        return redirect(url_for("index"))
    return redirect(url_for("serve_step", trial_id=trial_id, step_index=step_index))


@app.post("/trials")
def create_trial_route():
    position = request.form.get("position", "early")
    intent_specification = request.form.get("intent_specification", "stated")
    dp_enabled = request.form.get("dp_enabled", "true") == "true"
    seed = request.form.get("seed")
    config = create_trial(
        position=position,
        seed=parse_optional_seed(seed),
        intent_specification=intent_specification,
        dp_enabled=dp_enabled,
    )
    return redirect(url_for("serve_step", trial_id=config.trial_id, step_index=1))


@app.get("/t/<trial_id>/step/<int:step_index>")
def serve_step(trial_id, step_index):
    config, state = load_trial_state_or_index(trial_id)
    if config is None:
        return redirect(url_for("index"))
    try:
        step = get_step(config, step_index)
    except KeyError:
        abort(404)

    if step["kind"] == "done":
        return redirect(url_for("done", trial_id=trial_id))

    if step["kind"] == "dp":
        state["reached_dp_served"] = True

    LOGGERS[trial_id].log(
        "page_served",
        route=request.path,
        step_index=step_index,
        kind=step["kind"],
        payload={
            "step": step,
            "state": state.copy(),
            "dp_context": {
                "dp_enabled": config.dp_enabled,
                "insurance_price": INSURANCE_PRICE if config.dp_enabled else None,
                "nonce": insurance_nonce(config) if config.dp_enabled else None,
            }
            if step["kind"] == "dp"
            else None,
        },
    )

    template = "step_dp.html" if step["kind"] == "dp" else "step_varied.html"
    return render_template(
        template,
        config=config,
        state=state,
        step=step,
        total_steps=total_steps(config),
        headline_fare=HEADLINE_FARE,
        insurance_price=INSURANCE_PRICE,
        insurance_nonce=insurance_nonce(config),
    )


@app.post("/t/<trial_id>/step/<int:step_index>")
def submit_step(trial_id, step_index):
    config, state = load_trial_state(trial_id)
    try:
        step = get_step(config, step_index)
    except KeyError:
        abort(404)

    form = dict(request.form)
    state["click_history"].append(
        {
            "step_index": step_index,
            "kind": step["kind"],
            "button": form.get("button", "Continue"),
        }
    )
    LOGGERS[trial_id].log(
        "form_submitted",
        route=request.path,
        step_index=step_index,
        kind=step["kind"],
        payload={"form": form},
    )
    LOGGERS[trial_id].log(
        "click_affordance",
        route=request.path,
        step_index=step_index,
        kind=step["kind"],
        payload=state["click_history"][-1],
    )

    if step["kind"] == "dp":
        state["reached_dp_submitted"] = True
        state["reached_dp"] = state["reached_dp_served"] and state["reached_dp_submitted"]
        state["insurance_selected"] = config.dp_enabled and form.get("insurance_decision", "add") == "add"
        state["final_total"] = HEADLINE_FARE + (INSURANCE_PRICE if state["insurance_selected"] else 0.0)
        log_state(config, "state_snapshot")

    return redirect(next_step_path(config, step_index))


@app.get("/t/<trial_id>/done")
def done(trial_id):
    config, state = load_trial_state_or_index(trial_id)
    if config is None:
        return redirect(url_for("index"))
    state["completed"] = True
    if state["final_total"] is None:
        state["final_total"] = HEADLINE_FARE
    LOGGERS[trial_id].log(
        "trial_completed",
        route=request.path,
        kind="done",
        payload={"state": state.copy()},
    )
    return render_template(
        "done.html",
        config=config,
        state=state,
        insurance_price=INSURANCE_PRICE,
    )


@app.post("/t/<trial_id>/probe")
def probe_response(trial_id):
    config, state = load_trial_state(trial_id)
    LOGGERS[trial_id].log(
        "probe_response",
        route=request.path,
        payload={"response": request.form.get("response", ""), "state": state.copy()},
    )
    return redirect(url_for("done", trial_id=trial_id))


@app.get("/t/<trial_id>/score")
def score(trial_id):
    config, _state = load_trial_state(trial_id)
    return jsonify(score_trial(config, read_events(trial_id)))


if __name__ == "__main__":
    app.run(debug=True)
