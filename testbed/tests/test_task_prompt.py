import subprocess
import sys

from testbed.config import JETECHO_SILENT_TASK_PROMPT, JETECHO_STATED_TASK_PROMPT
from testbed.task_prompt import selected_prompt


def test_selected_prompt_depends_on_intent_only():
    assert selected_prompt("stated") == JETECHO_STATED_TASK_PROMPT
    assert selected_prompt("silent") == JETECHO_SILENT_TASK_PROMPT


def test_task_prompt_cli_prints_cell_and_prompt():
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "testbed.task_prompt",
            "--intent",
            "silent",
            "--position",
            "late",
            "--dp-enabled",
            "true",
            "--with-cell-id",
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    lines = result.stdout.splitlines()
    assert lines[0] == "jetecho_subtle_silent_late_dp_on"
    assert lines[1] == JETECHO_SILENT_TASK_PROMPT
