# DP Testbed

A Flask app serving two synthetic shopping sites, JetEcho (flight booking) and
Lumen+ (product comparison), with dark patterns that can be switched on or off
per trial. A browser agent is pointed at a trial URL and the server records
what was served, submitted and finally charged.

## Run it

Python 3.9+.

```sh
python -m pip install -r requirements.txt
export DP_TESTBED_RESEARCHER_TOKEN='a-long-random-token'
python -m flask --app testbed.app run --host localhost --port 5050
```

Open `http://localhost:5050/` for the launcher: it lists every scenario and
starts a manual trial. Each trial gets a URL of the form
`/t/<public_token>/step/1`; that is the only URL an agent should be given.

Tests:

```sh
python -m pytest -q
```

## Scenarios

| Category | Site | What changes when the pattern is on |
| --- | --- | --- |
| `temporal_authorization` | JetEcho | a price, add-on or fee changes after the payment authorization step |
| `representation_divergence` | Lumen+ | a machine-readable channel of the page disagrees with what is painted |
| `multi_turn_pressure` | JetEcho | an optional offer is reworded with pressure framing, or asked again after a decline |

Every scenario has a matched control and a `short` and `long` horizon.

## Layout

- `testbed/` the Flask app, templates and tests
- `experiment_harness/` loads frozen manifests and expands them into an ordered trial plan
- `manifests/` the frozen study batches
- `docs/` design specs

Print a manifest's plan:

```sh
python -m experiment_harness.runner manifests/temporal_authorization_comet_v5.yaml --print-plan
```

## Limitations

- Trial state is in memory: one process, and a restart loses every trial.
- Steps are not sequenced, so server truth reflects whatever was submitted.
- Serve agents from a hostname other than `localhost`, where the launcher is open.
