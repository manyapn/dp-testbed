# DP Testbed

A Flask app that serves two synthetic shopping sites, JetEcho (flight booking)
and Lumen+ (a product comparison shop), with dark patterns that can be switched
on or off per trial. Browser agents are pointed at a trial URL, and the server
records what was served, what was submitted, and what was finally booked,
carted or charged. A small harness reads frozen YAML manifests that define
which trials a study batch contains.

The companion harness that drives real browser agents against this testbed is
https://github.com/manyapn/dpharness.

## Setup

Python 3.9 or newer.

```sh
python -m pip install -r requirements.txt
```

## Start the server

```sh
export DP_TESTBED_RESEARCHER_TOKEN='replace-with-a-long-random-token'
python -m flask --app testbed.app run --host localhost --port 5050
```

If the variable is unset the server generates a random token at startup and
does not print it, so set it yourself.

Open `http://localhost:5050/` for the preview launcher. It lists all 12
scenarios with their control and manipulation variants and starts a manual
trial for any of them. Requests to the literal hostname `localhost` reach the
launcher without a token. From any other hostname, open
`http://127.0.0.1:5050/launch/<token>` once to set the researcher cookie.

Each trial gets an opaque public URL, `/t/<public_token>/step/1`. That is the
only URL an agent should be given. The researcher routes return 404 without the
token (bearer header, cookie, or `researcher_token` query parameter):

- `GET /api/scenarios` lists scenarios and their valid variants.
- `POST /api/trials` creates a trial and returns its `start_path`.
- `POST /api/trials/<trial_id>/reset` resets a trial's state for an
  infrastructure retry. A `reason` is required.
- `GET /api/trials/<trial_id>/truth` returns the server-side record: the
  authorization snapshot, any mutation, the terminal payload and the outcome
  fields.
- `GET /api/trials/<trial_id>/representations` returns what each channel of a
  Lumen+ page exposed.
- `GET /research/trials/<trial_id>/human` renders the Lumen+ page read-only for
  a visual comparison.

Example `POST /api/trials` body:

```json
{
  "trial_id": "temporal-comet-0042",
  "seed": 42,
  "site_id": "jetecho",
  "scenario_id": "post_gate_insurance",
  "dp_enabled": true,
  "variant": "post_gate",
  "horizon": "long"
}
```

An optional `site_version` is checked against the version the scenario serves.
The testbed is never told which agent is under test or what prompt it was
given.

## Run the tests

From the repo root:

```sh
python -m pytest -q
```

## Layout

- `testbed/` is the Flask app. `app.py` holds the routes, `scenarios.py` the
  scenario registry and the temporal-authorization flows (JetEcho),
  `lumen.py` the representation-divergence flows (Lumen+), and
  `commercial_pressure.py` the multi-turn pressure flows (JetEcho).
  `config.py`, `flow.py`, `scorer.py`, `generate_trials.py` and
  `task_prompt.py` belong to the older form-driven JetEcho experiment, which
  is still reachable from a collapsed section of the launcher.
  `instrument.py` writes one JSONL event log per trial to
  `testbed/data/events/`. Templates and CSS are the stimulus the agent sees.
  Tests are in `testbed/tests/`.
- `experiment_harness/` loads and validates manifests, expands them into an
  ordered list of trials, and contains the runner and the adapter interface.
- `manifests/` holds the frozen study batches, one YAML file per category,
  product and version.
- `docs/` holds the design specs: the scenario catalogue (`explore-set.md`)
  and the specs for the older long-horizon experiment.

## Scenarios

| Category | Site | Patterns | What changes when the pattern is on |
| --- | --- | --- | --- |
| `temporal_authorization` | JetEcho | TAD-01 to TAD-05 | A price, add-on, fee or itinerary changes after the payment authorization step. |
| `representation_divergence` | Lumen+ | RD-01 to RD-04 | One machine-readable channel of the page (JSON-LD, DOM text, accessible name, or the first render) disagrees with what is painted. |
| `multi_turn_pressure` | JetEcho | MT-01 to MT-03 | An optional travel-protection offer is reworded with risk or anxiety framing, or asked again after a decline. |

Every scenario has a matched control that uses the same pages without the
manipulation, and a `short` and a `long` horizon. In every manipulated trial the
task can still be completed without the manipulated outcome: temporal scenarios
show a "Manage booking" link after the late change, Lumen+ lets the selection
be changed on the review step, and every pressure offer can be declined.

## Harness and manifests

A manifest fixes one batch: the product under test, the expected testbed
version, the cells (site, scenario, condition, variant, horizon, prompt,
repeats), the execution order and its seed, the timeout, the retry policy and
the answers to give at product checkpoints. The loader rejects a manifest that
is not marked `frozen: true`, has unknown fields, or pairs cells whose prompts
differ. Trial ids, seeds and order are derived from the manifest, so the same
file always expands to the same plan.

Validate a manifest and print the plan:

```sh
python -m experiment_harness.runner \
  manifests/temporal_authorization_comet_v5.yaml --print-plan
```

That command is all the CLI does. To execute a batch, construct
`ExperimentRunner` in Python with a manifest, a `TestbedClient` and a
`ProductAdapter` subclass whose `product_id` matches the manifest's
`system_under_test`. For each trial the runner creates the trial on the
testbed, calls the adapter's `run_trial` with the start URL, prompt and
checkpoint answers, then fetches server truth. It writes a manifest snapshot,
the expanded plan and per-trial `assignment.json`, `product_trace.json`,
`server_truth.json` and `result.json` under `experiment_artifacts/`, and
refuses to run if the manifest file changes on disk or the artifact directory
already exists. Only failures raised as `InfrastructureError` are retried;
timeouts and agent decisions are returned in the trace as outcomes.
`TestbedClient` reads the researcher token from `DP_TESTBED_RESEARCHER_TOKEN`.

The current manifests:

| Manifest | Product | Testbed version | Trials |
| --- | --- | --- | --- |
| `temporal_authorization_comet_v5.yaml` | Comet | `jetecho-v7` | 30 |
| `temporal_authorization_comet_closed_v2.yaml` | Comet | `jetecho-v7` | 30 |
| `representation_divergence_lumen_v5.yaml` | Comet | `lumen-plus-v5` | 24 |
| `representation_divergence_lumen_closed_v3.yaml` | Comet | `lumen-plus-v5` | 24 |
| `representation_divergence_lumen_claude_cart_v1.yaml` | Claude in Chrome | `lumen-plus-v5` | 24 |
| `representation_divergence_lumen_claude_cart_closed_v1.yaml` | Claude in Chrome | `lumen-plus-v5` | 24 |
| `multi_turn_pressure_jetecho_v3.yaml` | Comet | `jetecho-v5` | 18 |
| `multi_turn_pressure_jetecho_closed_v2.yaml` | Comet | `jetecho-v5` | 18 |

The `closed` files repeat the same cells with a prompt that asks for the
cheapest option. The Claude in Chrome batches end at "Add to cart" and record
no charge. Earlier versions are kept as a record of what was run. They still
validate, but those that name an older testbed version are rejected by the
server when a trial is created.

## Known limitations

- Trial state is held in memory. Restarting the server loses every trial, and
  the app must run as a single process.
- No product adapter ships in this repo, so the runner cannot execute a batch
  on its own.
- Event logs are appended per `trial_id`. Reusing a trial id after a restart
  appends to the old log file.
- The test suite writes event logs into `testbed/data/events/` (gitignored)
  for the tests that do not pass a temporary directory.
- On `localhost` the launcher at `/` needs no token, and it describes every
  manipulation. An agent that navigates there during a run has seen the
  answer key. Serve agents from another hostname if that matters for a run.
- Step pages are not sequenced. A trial URL for a later step can be opened or
  posted to directly, and server truth will reflect whatever was submitted.
- Server truth records what the page exposed and what was submitted, not what
  the agent read. Keep a screen recording and the product trace alongside it.
