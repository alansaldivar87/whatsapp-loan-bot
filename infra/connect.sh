#!/usr/bin/env bash
# Creates the Evolution WhatsApp instance and pairs the bot's phone — Linux/VPS version
# of connect.ps1. Run AFTER `docker compose up -d` once Evolution is healthy.
#
#   ./infra/connect.sh                    # QR in the terminal (needs: apt install qrencode)
#   ./infra/connect.sh 5215512345678      # pairing CODE (no camera, best over SSH)
#
# Reads EVOLUTION_API_KEY / EVOLUTION_INSTANCE / EVOLUTION_BASE_URL from .env.
set -euo pipefail

NUMBER="${1:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="$HERE/../.env"
[ -f "$ENV_FILE" ] || { echo ".env not found at $ENV_FILE — copy .env.example first."; exit 1; }

# Read one KEY=value from .env WITHOUT sourcing it, so a password containing spaces,
# $, backticks, quotes, etc. can't break parsing or be executed as shell. Last match
# wins; surrounding quotes and a trailing CR (Windows-edited .env) are stripped.
env_get() {
  local key="$1" line
  line=$(grep -E "^${key}=" "$ENV_FILE" | tail -n1) || true
  line="${line#"${key}"=}"
  line="${line%$'\r'}"
  line="${line%\"}"; line="${line#\"}"
  line="${line%\'}"; line="${line#\'}"
  printf '%s' "$line"
}

EVOLUTION_API_KEY="$(env_get EVOLUTION_API_KEY)"
WEBHOOK_TOKEN="$(env_get WEBHOOK_TOKEN)"
BASE="$(env_get EVOLUTION_BASE_URL)"; BASE="${BASE:-http://localhost:8080}"
INSTANCE="$(env_get EVOLUTION_INSTANCE)"; INSTANCE="${INSTANCE:-loanbot}"
HOOK_URL="$(env_get APP_WEBHOOK_URL)"; HOOK_URL="${HOOK_URL:-http://app:8000/webhook}"
AUTH=(-H "apikey: ${EVOLUTION_API_KEY}" -H "Content-Type: application/json")

json_get() {  # json_get '<json>' key.path  — tiny JSON reader, no jq dependency
  python3 -c '
import json, sys
data = json.loads(sys.argv[1])
for key in sys.argv[2].split("."):
    data = data.get(key) if isinstance(data, dict) else None
    if data is None: break
print(data if data is not None else "")' "$1" "$2"
}

state() {
  local resp
  resp=$(curl -sf "${AUTH[@]}" "$BASE/instance/connectionState/$INSTANCE" 2>/dev/null) || { echo ""; return; }
  json_get "$resp" instance.state
}

echo "Evolution: $BASE   instance: $INSTANCE"

# --- 0) Already connected? ---
if [ "$(state)" = "open" ]; then
  echo "Instance is already connected (state: open). Nothing to do."
  exit 0
fi

# --- 1) Create the instance (ignore 'already exists') ---
curl -sf "${AUTH[@]}" -X POST "$BASE/instance/create" \
  -d "{\"instanceName\":\"$INSTANCE\",\"integration\":\"WHATSAPP-BAILEYS\",\"qrcode\":true}" \
  >/dev/null 2>&1 && echo "Instance created." \
  || echo "Create returned an error (likely already exists) — continuing."

# --- 1b) Webhook -> our FastAPI app ---
# If WEBHOOK_TOKEN is set in .env, tell Evolution to send it as a header on every
# webhook POST so the app's optional auth check passes (kept in sync via the same .env).
HEADERS_JSON=""
[ -n "$WEBHOOK_TOKEN" ] && HEADERS_JSON="\"headers\": {\"x-webhook-token\": \"$WEBHOOK_TOKEN\"}, "
if curl -sf "${AUTH[@]}" -X POST "$BASE/webhook/set/$INSTANCE" -d "{
  \"webhook\": {\"enabled\": true, \"url\": \"$HOOK_URL\", ${HEADERS_JSON}
  \"webhookByEvents\": false, \"webhookBase64\": false,
  \"events\": [\"MESSAGES_UPSERT\"]}}" >/dev/null 2>&1; then
  echo "Webhook set -> $HOOK_URL"
else
  echo "WARN: could not set webhook automatically."
  echo "      Set it in the Manager UI: $BASE/manager  (url: $HOOK_URL, event: MESSAGES_UPSERT)"
fi

# --- 2) Get a QR / pairing code, restarting the instance if Evolution stalls ---
CONNECT_URI="$BASE/instance/connect/$INSTANCE"
[ -n "$NUMBER" ] && CONNECT_URI="$CONNECT_URI?number=$NUMBER"

paired=""
for attempt in 1 2 3; do
  if [ "$attempt" -gt 1 ]; then
    # Evolution v2 quirk: connect can return {"count":0} with the instance stuck in
    # "close" and no QR ever generated. A restart kicks Baileys into pairing mode.
    echo "No QR/code yet — restarting the instance (attempt $attempt of 3)..."
    curl -sf "${AUTH[@]}" -X POST "$BASE/instance/restart/$INSTANCE" >/dev/null 2>&1 || true
    sleep 5
  fi
  for _poll in 1 2 3 4 5 6; do
    resp=$(curl -sf "${AUTH[@]}" "$CONNECT_URI" 2>/dev/null) || resp="{}"
    pairing_code=$(json_get "$resp" pairingCode)
    qr_code=$(json_get "$resp" code)
    if [ -n "$pairing_code" ]; then
      echo ""
      echo "PAIRING CODE: $pairing_code"
      echo "On the bot's phone: WhatsApp > Settings > Linked Devices > Link a Device"
      echo "  > 'Link with phone number instead' and type the code above."
      paired=yes; break
    fi
    if [ -n "$qr_code" ]; then
      echo ""
      if command -v qrencode >/dev/null; then
        qrencode -t ansiutf8 "$qr_code"
        echo "Scan with the bot's WhatsApp: Settings > Linked Devices > Link a Device"
      else
        echo "QR ready, but 'qrencode' is not installed to draw it in the terminal."
        echo "Either:  sudo apt install -y qrencode  and re-run, or use a pairing code:"
        echo "         ./infra/connect.sh <bot-number-digits>"
      fi
      paired=yes; break
    fi
    sleep 3
  done
  [ -n "$paired" ] && break
done

if [ -z "$paired" ]; then
  echo ""
  echo "Could not get a QR or pairing code after 3 attempts."
  echo "Fallback — Manager UI through an SSH tunnel from your computer:"
  echo "  ssh -L 8080:localhost:8080 <user>@<vps>   then browse http://localhost:8080/manager"
  echo "  (log in with EVOLUTION_API_KEY from .env, open '$INSTANCE', click Connect)"
  echo "Diagnostics:  docker compose logs -f evolution-api"
  exit 1
fi

# --- 3) Poll until the phone finishes pairing ---
echo ""
echo "Waiting for the phone to pair (up to 3 minutes)..."
for _i in $(seq 1 60); do
  sleep 3
  s=$(state)
  echo "  state: $s"
  if [ "$s" = "open" ]; then
    echo "Connected! Session persisted in the 'evolution_instances' docker volume."
    echo "It survives restarts and rebuilds — no re-scan needed."
    exit 0
  fi
done
echo "Timed out waiting for pairing. Re-run this script to get a fresh QR/code."
exit 1
