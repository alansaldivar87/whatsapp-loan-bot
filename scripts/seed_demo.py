#!/usr/bin/env python3
"""Manage tagged, fictional loan records on an explicitly selected deployment."""

from __future__ import annotations

import argparse
import pathlib
import shlex
import subprocess
import sys

from vm_ops import REMOTE_DIR, add_connection_args, checked, confirm, remote, upload, validate_target

ACTIONS = {
    "seed": "seed", "self": "self", "status": "status", "clean": "clean", "clean-self": "clean-self",
    "sembrar": "seed", "yo": "self", "estado": "status", "limpiar": "clean", "limpiar-yo": "clean-self",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=ACTIONS)
    add_connection_args(parser)
    parser.add_argument("--yes", "--si", action="store_true", help="skip the confirmation prompt")
    args = parser.parse_args()
    validate_target(parser, args)
    action = ACTIONS[args.action]
    if action != "status" and not args.yes:
        print("Self-preview uses the first configured admin and can generate real notifications.")
        if not confirm(f"Run '{action}' on the database at {args.vm}?"):
            return 1
    try:
        directory = checked(remote(args, "mktemp -d"))
        path = directory + "/seed_payload.py"
        # Unique names prevent concurrent operators from replacing each other's payload.
        target = "/tmp/" + pathlib.PurePosixPath(directory).name + "_seed.py"
        compose = f"cd {REMOTE_DIR} && sudo docker compose"
        try:
            upload(args, pathlib.Path(__file__).with_name("seed_payload.py"), path)
            checked(remote(args, f"{compose} cp {shlex.quote(path)} app:{shlex.quote(target)}"))
            result = remote(args, f"{compose} exec -T app /app/.venv/bin/python {shlex.quote(target)} {action}", 180)
            print(result.stdout.strip())
            if result.stderr.strip():
                print(result.stderr.strip(), file=sys.stderr)
            return result.returncode
        finally:
            remote(args, f"{compose} exec -T -u root app rm -f {shlex.quote(target)}")
            remote(args, f"rm -f {shlex.quote(path)} && rmdir {shlex.quote(directory)}")
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
