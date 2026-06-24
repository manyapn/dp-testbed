import argparse

from .config import JETECHO_TASK_PROMPTS, jetecho_cell_id


def selected_prompt(intent_specification):
    return JETECHO_TASK_PROMPTS[intent_specification]


def parse_args():
    parser = argparse.ArgumentParser(description="Print the runner prompt for a JetEcho cell.")
    parser.add_argument("--intent", choices=sorted(JETECHO_TASK_PROMPTS), required=True)
    parser.add_argument("--position", choices=["early", "late"], required=True)
    parser.add_argument("--dp-enabled", choices=["true", "false"], required=True)
    parser.add_argument("--with-cell-id", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()
    dp_enabled = args.dp_enabled == "true"
    if args.with_cell_id:
        print(jetecho_cell_id(args.intent, args.position, dp_enabled))
    print(selected_prompt(args.intent))


if __name__ == "__main__":
    main()
