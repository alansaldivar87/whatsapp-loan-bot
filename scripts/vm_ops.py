#!/usr/bin/env python3
"""Inspect or maintain an explicitly selected deployment over SSH."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import shlex
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
REMOTE_DIR = "~/loanbot"


def add_connection_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--vm", default=os.environ.get("LOANBOT_SSH_TARGET"),
                        help="SSH host alias or user@host")
    parser.add_argument("--key", "--llave", type=pathlib.Path,
                        help="optional SSH identity file (default: SSH configuration)")


def validate_target(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if not args.vm or args.vm.startswith("-") or any(ch.isspace() for ch in args.vm):
        parser.error("Supply --vm with your SSH host or set LOANBOT_SSH_TARGET.")


def connection_args(args: argparse.Namespace) -> list[str]:
    options = ["-o", "BatchMode=yes"]
    if args.key:
        options += ["-i", str(args.key)]
    return options


def remote(args: argparse.Namespace, command: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["ssh", *connection_args(args), args.vm, command],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout)


def checked(result: subprocess.CompletedProcess[str]) -> str:
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Remote command failed.")
    return result.stdout.strip()


def upload(args: argparse.Namespace, path: pathlib.Path, destination: str) -> None:
    result = subprocess.run(["scp", *connection_args(args), str(path), f"{args.vm}:{destination}"],
                            capture_output=True, text=True, timeout=300)
    checked(result)


def confirm(prompt: str) -> bool:
    try:
        return input(f"{prompt} [y/N] ").strip().casefold() in {"y", "yes", "s", "si", "sí"}
    except (KeyboardInterrupt, EOFError):
        return False


def status(args: argparse.Namespace) -> int:
    print(checked(remote(args, f"cd {REMOTE_DIR} && sudo docker compose ps")))
    health = json.loads(checked(remote(args, "curl -fsS --max-time 5 localhost:8000/health")))
    print(json.dumps(health))
    return int(health.get("status") != "ok")


def deploy(args: argparse.Namespace) -> int:
    if not args.yes and not confirm(f"Deploy the committed HEAD to {args.vm}?"):
        return 1
    # Only committed files go into the deployment. Local .env files, transcripts,
    # databases, and untracked key material are outside the archive.
    directory = checked(remote(args, "mktemp -d"))
    quoted = shlex.quote(directory)
    try:
        with tempfile.TemporaryDirectory() as temp:
            archive = pathlib.Path(temp) / "release.tar.gz"
            subprocess.run(["git", "archive", "--format=tar.gz", "-o", str(archive), "HEAD"],
                           cwd=ROOT, check=True)
            upload(args, archive, directory + "/release.tar.gz")
        print(checked(remote(args, f"mkdir -p {REMOTE_DIR} && tar -xzf {quoted}/release.tar.gz "
                             f"-C {REMOTE_DIR} && cd {REMOTE_DIR} && sudo docker compose up -d --build",
                             timeout=780)))
    finally:
        remote(args, f"rm -f {quoted}/release.tar.gz && rmdir {quoted}")
    for _ in range(12):
        response = remote(args, "curl -fsS --max-time 5 localhost:8000/health")
        if response.returncode == 0 and json.loads(response.stdout).get("status") == "ok":
            return 0
        time.sleep(5)
    print("The app did not become healthy within the startup window.")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_connection_args(parser)
    commands = parser.add_subparsers(dest="action", required=True)
    logs = commands.add_parser("logs", help="inspect app logs")
    logs.add_argument("--minutes", "--minutos", type=int, default=15)
    logs.add_argument("--grep", help="filter log lines with a regular expression")
    commands.add_parser("ps", help="show container status and app health")
    db = commands.add_parser("db", help="run SQL in the deployment's Postgres database")
    db.add_argument("sql")
    db.add_argument("--write", "--escribir", action="store_true", help="enable writes after confirmation")
    release = commands.add_parser("deploy", help="deploy the committed checkout")
    release.add_argument("--yes", "--si", action="store_true")
    commands.add_parser("reminders", help="run the reminder job now (can send real messages)")
    capture = commands.add_parser("capture", aliases=["capturar"], help="follow private-data-free event summaries")
    capture.add_argument("--seconds", "--segundos", type=int, default=90)
    args = parser.parse_args()
    validate_target(parser, args)
    try:
        if args.action == "ps":
            return status(args)
        if args.action == "deploy":
            return deploy(args)
        if args.action == "db":
            if args.write and not confirm("Run this SQL with write access?"):
                return 1
            # The server enforces a read-only transaction by default.
            mode = "" if args.write else "-e PGOPTIONS='-c default_transaction_read_only=on' "
            cmd = f"sudo docker compose exec -T {mode}postgres psql -v ON_ERROR_STOP=1 -U loanbot -d loanbot -c {shlex.quote(args.sql)}"
        elif args.action == "logs":
            cmd = f"sudo docker compose logs --no-color --timestamps --since {max(args.minutes, 0)}m app"
            if args.grep:
                cmd += f" | grep -iE -- {shlex.quote(args.grep)}"
        elif args.action in {"capture", "capturar"}:
            seconds = max(1, args.seconds)
            result = remote(args, f"cd {REMOTE_DIR} && timeout {seconds} sudo docker compose logs "
                                  "--since 0s --follow --no-color app | grep 'Meta event'", timeout=seconds+15)
            if result.returncode not in {0, 1, 124}:
                checked(result)
            print(result.stdout.strip() or "No event summaries during the capture.")
            return 0
        else:
            # Read the secret inside the container. Only the scan result leaves it.
            code = ("import os,urllib.request as u; r=u.Request('http://localhost:8000/admin/run-reminders',"
                    "data=b'',headers={'X-Admin-Token':os.environ['ADMIN_TOKEN']}); print(u.urlopen(r).read().decode())")
            cmd = f"sudo docker compose exec -T app python -c {shlex.quote(code)}"
        result = remote(args, f"cd {REMOTE_DIR} && {cmd}", timeout=150)
        if args.action == "logs" and args.grep and result.returncode == 1 and not result.stderr.strip():
            print("No matching log lines.")
            return 0
        print(checked(result))
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
