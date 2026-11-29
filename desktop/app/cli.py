"""Headless CLI entrypoint for LightGPT."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.container import ApplicationContainer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LightGPT Headless CLI")
    parser.add_argument("prompt", nargs="*", help="Prompt to send to LightGPT")
    parser.add_argument("-m", "--model", default=None, help="Model override (default: auto)")
    parser.add_argument("--health", action="store_true", help="Check proxy health and exit")
    args = parser.parse_args(argv)

    container = ApplicationContainer(base_dir=ROOT_DIR)
    if args.health:
        print(container.provider.health())
        return 0

    prompt_text = " ".join(args.prompt).strip()
    if not prompt_text:
        prompt_text = sys.stdin.read().strip()
    if not prompt_text:
        parser.print_help()
        return 1

    conv = container.chat_service.create_conversation(model=args.model)
    container.chat_service.send_message(
        conv,
        prompt_text,
        on_delta=lambda d: (sys.stdout.write(d), sys.stdout.flush()),
    )
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
