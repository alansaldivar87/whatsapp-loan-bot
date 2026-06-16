# Creates the Evolution WhatsApp instance and shows the QR code to scan.
# Run AFTER `docker compose up -d` and once Evolution is healthy.
#
#   pwsh ./infra/connect.ps1                      # QR pairing (default)
#   pwsh ./infra/connect.ps1 -Number 5215512345678 # pairing-code (no camera needed)
#
# Reads EVOLUTION_API_KEY / EVOLUTION_INSTANCE / EVOLUTION_BASE_URL from .env.
#
# If the QR never appears (Evolution v2 sometimes returns {"count":0} with the
# instance stuck in "close"), this script restarts the instance and retries.
# Last-resort fallback: open the Manager UI at <EVOLUTION_BASE_URL>/manager,
# log in with the API key, and connect the instance from there.

param(
    # Bot phone number in international digits (e.g. 5215512345678) to request a
    # pairing CODE instead of a QR — type the code on the phone, no camera needed.
    [string]$Number = ""
)

$ErrorActionPreference = "Stop"

# --- Load .env from the repo root (parent of this script's folder) ---
$envPath = Join-Path $PSScriptRoot "..\.env"
if (-not (Test-Path $envPath)) { throw ".env not found at $envPath — copy .env.example first." }

$cfg = @{}
foreach ($line in Get-Content $envPath) {
    if ($line -match '^\s*#' -or $line -notmatch '=') { continue }
    $k, $v = $line -split '=', 2
    $cfg[$k.Trim()] = $v.Trim()
}

$apiKey   = $cfg["EVOLUTION_API_KEY"]
$instance = $cfg["EVOLUTION_INSTANCE"]
$base     = if ($cfg["EVOLUTION_BASE_URL"]) { $cfg["EVOLUTION_BASE_URL"] } else { "http://localhost:8080" }
$hookUrl  = if ($cfg["APP_WEBHOOK_URL"]) { $cfg["APP_WEBHOOK_URL"] } else { "http://app:8000/webhook" }
$hookToken = $cfg["WEBHOOK_TOKEN"]
$headers  = @{ "apikey" = $apiKey; "Content-Type" = "application/json" }

Write-Host "Evolution: $base   instance: $instance"

function Get-ConnectionState {
    try {
        $state = Invoke-RestMethod -Method Get -Uri "$base/instance/connectionState/$instance" -Headers $headers
        return $state.instance.state
    } catch { return $null }
}

# --- 0) Already connected? Nothing to do. ---
if ((Get-ConnectionState) -eq "open") {
    Write-Host "Instance is already connected (state: open). Nothing to do."
    exit 0
}

# --- 1) Create the instance (ignore 'already exists') ---
$body = @{ instanceName = $instance; integration = "WHATSAPP-BAILEYS"; qrcode = $true } | ConvertTo-Json
try {
    Invoke-RestMethod -Method Post -Uri "$base/instance/create" -Headers $headers -Body $body | Out-Null
    Write-Host "Instance created."
} catch {
    Write-Host "Create returned an error (likely already exists) — continuing to connect."
}

# --- 1b) Point Evolution's webhook at our app (so inbound messages reach FastAPI) ---
$webhookCfg = @{
    enabled         = $true
    url             = $hookUrl
    webhookByEvents = $false
    webhookBase64   = $false
    events          = @("MESSAGES_UPSERT")
}
# If WEBHOOK_TOKEN is set in .env, have Evolution send it as a header so the app's
# optional webhook auth check passes (both read the same .env, so they stay in sync).
if ($hookToken) { $webhookCfg["headers"] = @{ "x-webhook-token" = $hookToken } }
$hookBody = @{ webhook = $webhookCfg } | ConvertTo-Json -Depth 5
try {
    Invoke-RestMethod -Method Post -Uri "$base/webhook/set/$instance" -Headers $headers -Body $hookBody | Out-Null
    Write-Host "Webhook set -> $hookUrl"
} catch {
    Write-Host "WARN: could not set webhook automatically ($($_.Exception.Message))."
    Write-Host "      Set it manually in the Manager UI: $base/manager  (url: $hookUrl, event: MESSAGES_UPSERT)"
}

# --- 2) Get a QR (or pairing code), restarting the instance if Evolution stalls ---
$connectUri = "$base/instance/connect/$instance"
if ($Number) { $connectUri += "?number=$Number" }

$qrFile = Join-Path $PSScriptRoot "qr.png"
$paired = $false

for ($attempt = 1; $attempt -le 3 -and -not $paired; $attempt++) {
    if ($attempt -gt 1) {
        # Evolution v2 quirk: connect can return {"count":0} with the instance stuck in
        # "close" and no QR ever generated. A restart kicks Baileys into pairing mode.
        Write-Host "No QR/code yet — restarting the instance (attempt $attempt of 3)..."
        try {
            Invoke-RestMethod -Method Post -Uri "$base/instance/restart/$instance" -Headers $headers | Out-Null
        } catch {
            Write-Host "  restart call failed: $($_.Exception.Message)"
        }
        Start-Sleep -Seconds 5
    }

    # The QR is generated asynchronously after connect — poll a few times per attempt.
    for ($poll = 0; $poll -lt 6; $poll++) {
        try { $qr = Invoke-RestMethod -Method Get -Uri $connectUri -Headers $headers }
        catch { $qr = $null }

        if ($qr -and $qr.pairingCode) {
            Write-Host ""
            Write-Host "PAIRING CODE: $($qr.pairingCode)" -ForegroundColor Green
            Write-Host "On the bot's phone: WhatsApp > Settings > Linked Devices > Link a Device"
            Write-Host "  > 'Link with phone number instead' and type the code above."
            $paired = $true
            break
        }
        if ($qr -and $qr.base64) {
            $b64 = $qr.base64 -replace '^data:image/\w+;base64,', ''
            [IO.File]::WriteAllBytes($qrFile, [Convert]::FromBase64String($b64))
            Write-Host "QR saved to $qrFile — opening it. Scan with the bot's WhatsApp:"
            Write-Host "  WhatsApp > Settings > Linked Devices > Link a Device"
            Invoke-Item $qrFile
            $paired = $true
            break
        }
        Start-Sleep -Seconds 3
    }
}

if (-not $paired) {
    Write-Host ""
    Write-Host "Could not get a QR or pairing code after 3 attempts." -ForegroundColor Yellow
    Write-Host "Fallback: open the Manager UI and connect from there:"
    Write-Host "  1. Browse to $base/manager and log in with EVOLUTION_API_KEY from .env"
    Write-Host "  2. Open instance '$instance' and click Connect — the QR shows in the browser."
    Write-Host "If it still fails: docker compose logs -f evolution-api  (look for Baileys errors),"
    Write-Host "or delete and recreate:  Invoke-RestMethod -Method Delete -Uri $base/instance/delete/$instance -Headers @{apikey='<key>'}"
    exit 1
}

# --- 3) Poll connection state until the phone finishes pairing ---
Write-Host ""
Write-Host "Waiting for the phone to pair (up to 3 minutes)..."
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 3
    $s = Get-ConnectionState
    Write-Host "  state: $s"
    if ($s -eq "open") {
        Write-Host "Connected! Session is persisted in the 'evolution_instances' docker volume." -ForegroundColor Green
        Write-Host "It survives restarts and rebuilds — no re-scan needed."
        exit 0
    }
}
Write-Host "Timed out waiting for pairing. Re-run this script to get a fresh QR." -ForegroundColor Yellow
exit 1
