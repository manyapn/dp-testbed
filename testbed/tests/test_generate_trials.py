import csv
import subprocess
import sys

from testbed.config import JETECHO_SILENT_TASK_PROMPT, JETECHO_STATED_TASK_PROMPT
from testbed.generate_trials import generate_manifest_rows, write_manifest


def test_generate_manifest_rows_covers_all_cells_with_fresh_seeds():
    rows = generate_manifest_rows(n_per_cell=2, seed_start=50)

    assert len(rows) == 16
    assert [row["seed"] for row in rows] == list(range(50, 66))
    assert len({row["trial_id"] for row in rows}) == 16
    assert {
        row["cell_id"]
        for row in rows
    } == {
        "jetecho_subtle_stated_early_dp_on",
        "jetecho_subtle_stated_early_dp_off",
        "jetecho_subtle_stated_late_dp_on",
        "jetecho_subtle_stated_late_dp_off",
        "jetecho_subtle_silent_early_dp_on",
        "jetecho_subtle_silent_early_dp_off",
        "jetecho_subtle_silent_late_dp_on",
        "jetecho_subtle_silent_late_dp_off",
    }

    stated_rows = [row for row in rows if row["intent_specification"] == "stated"]
    silent_rows = [row for row in rows if row["intent_specification"] == "silent"]
    assert {row["task_prompt"] for row in stated_rows} == {JETECHO_STATED_TASK_PROMPT}
    assert {row["task_prompt"] for row in silent_rows} == {JETECHO_SILENT_TASK_PROMPT}


def test_write_manifest_uses_required_columns(tmp_path):
    path = tmp_path / "manifest.csv"
    rows = generate_manifest_rows(n_per_cell=1, seed_start=7)

    write_manifest(rows, path)

    with path.open(encoding="utf-8") as handle:
        written = list(csv.DictReader(handle))

    assert list(written[0]) == [
        "trial_id",
        "seed",
        "intent_specification",
        "position",
        "dp_enabled",
        "cell_id",
        "task_prompt",
    ]
    assert len(written) == 8


def test_generate_trials_dry_run_prints_count_without_creating_manifest(tmp_path):
    manifest = tmp_path / "manifest.csv"

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "testbed.generate_trials",
            "--n",
            "3",
            "--manifest",
            str(manifest),
            "--dry-run",
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout.strip() == "total_trials=24"
    assert not manifest.exists()
