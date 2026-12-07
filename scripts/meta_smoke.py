#!/usr/bin/env python3
"""One-shot check that the Meta Cloud API credentials in .env actually work.

Run it right after pasting a fresh META_ACCESS_TOKEN into .env. It:

1. validates the token against the phone number (Graph GET), so a bad token is
   reported as a bad token instead of a mysterious failed send;
2. sends the ``hello_world`` template to the admin phone — a template, not free
   text, because outside a 24-hour window Meta silently rejects free-form
   messages (error 131047);
3. only on success flips ``WHATSAPP_PROVIDER`` to ``meta`` in .env, so a failed
   run never leaves the app pointing at credentials that don't work.

Stdlib only (urllib, no httpx) so it runs with any Python 3.12+ without
activating the app virtualenv. The token is never printed — only its length.

    python scripts/meta_smoke.py
    python scripts/meta_smoke.py --to +12025550100 --keep-provider
"""

from __future__ import annotations

import argparse
import getpass
import json
import pathlib
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
ERROR_HINTS = {
    190: "The access token is invalid or has expired. Generate a new one in your Meta app.",
    100: "Check the parameters, including META_PHONE_NUMBER_ID.",
    131030: "Add and verify the recipient in the test sender's allowed recipients.",
    131047: "The service window is closed. Use an approved template for an eligible use case.",
    133010: "Register the number in your WhatsApp Business account.",
}


def read_env(path: pathlib.Path) -> dict[str, str]:
    """Parse KEY=VALUE lines, ignoring blanks, comments and inline `# ...` trailers."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.split(" #")[0].strip().strip('"').strip("'")
        values[key.strip()] = value
    return values


def set_env_value(path: pathlib.Path, key: str, value: str) -> None:
    """Rewrite one KEY's value in place, preserving order, comments and trailers."""
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, raw in enumerate(lines):
        stripped = raw.strip()
        if stripped.startswith("#") or "=" not in stripped:
            continue
        if stripped.partition("=")[0].strip() != key:
            continue
        current = raw.partition("=")[2]
        comment = f"  #{current.split('#', 1)[1]}" if "#" in current else ""
        lines[i] = f"{key}={value}{comment}"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return
    raise KeyError(f"{key} is missing from {path}")


def graph(url: str, token: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    """Call Graph and return the parsed body. Errors come back as {'error': {...}}
    rather than raising, so the caller can explain the error."""
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    request.add_header("Authorization", f"Bearer {token}")
    if data:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:
            return json.loads(resp.read())  # type: ignore[no-any-return]
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            return json.loads(body)  # type: ignore[no-any-return]
        except ValueError:
            return {"error": {"message": f"HTTP {exc.code}: {body[:300]}", "code": exc.code}}
    except urllib.error.URLError as exc:
        return {"error": {"message": f"Graph connection failed: {exc.reason}", "code": 0}}


def explain(result: dict[str, object], token: str = "") -> str:
    """Turn a Graph error object into an actionable message.

    Graph echoes the offending token back in some messages ("Malformed access
    token EAA..."), so redact it before printing — this script's contract is that
    the token never reaches the terminal."""
    error = result.get("error")
    if not isinstance(error, dict):
        return "Unexpected response from Meta."
    code = error.get("code")
    detail = str(error.get("error_user_msg") or error.get("message") or "no detail")
    if token:
        detail = detail.replace(token, "<redacted>")
    hint = ERROR_HINTS.get(code if isinstance(code, int) else -1)
    return f"{detail}\n     -> {hint}" if hint else detail


def prompt_for_token() -> str:
    """Store a supplied token locally without echoing it to an interactive terminal."""
    print("Open https://developers.facebook.com/apps/ and select your own WhatsApp app.")
    try:
        token = (getpass.getpass("Access token: ") if sys.stdin.isatty()
                 else sys.stdin.readline()).strip()
    except (KeyboardInterrupt, EOFError):
        return ""
    if not token.startswith("EAA") or len(token) < 50:
        print("The supplied value does not look like a Meta access token.")
        return ""
    set_env_value(ENV_PATH, "META_ACCESS_TOKEN", token)
    return token


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Meta credentials and send a test template.")
    parser.add_argument("--to", help="recipient in E.164 format (defaults to the first configured admin)")
    parser.add_argument("--keep-provider", action="store_true", help="preserve the configured provider")
    args = parser.parse_args()
    env = read_env(ENV_PATH)
    admins = [p.strip() for p in env.get("ADMIN_PHONES", "").split(",") if p.strip()]
    recipient = args.to or next(iter(admins), "")
    if not recipient:
        parser.error("Supply --to or set ADMIN_PHONES before sending a test message.")
    phone_id = env.get("META_PHONE_NUMBER_ID")
    if not phone_id:
        parser.error("Set META_PHONE_NUMBER_ID in .env.")
    token = env.get("META_ACCESS_TOKEN") or prompt_for_token()
    if not token:
        return 1
    base = "https://graph.facebook.com/" + env.get("META_API_VERSION", "v25.0")
    info = graph(f"{base}/{phone_id}?fields=id,quality_rating", token)
    if "error" in info:
        print(explain(info, token))
        return 1
    print("The sender is accessible. Sending the hello_world test template.")
    sent = graph(f"{base}/{phone_id}/messages", token, {
        "messaging_product": "whatsapp", "recipient_type": "individual",
        "to": "".join(ch for ch in recipient if ch.isdigit()), "type": "template",
        "template": {"name": "hello_world", "language": {"code": "en_US"}},
    })
    if "error" in sent:
        print(explain(sent, token))
        return 1
    print("Meta accepted the message. Check the selected recipient for delivery.")
    if not args.keep_provider and env.get("WHATSAPP_PROVIDER") != "meta":
        set_env_value(ENV_PATH, "WHATSAPP_PROVIDER", "meta")
        print("Selected the Meta provider in .env. Restart the service to apply it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
