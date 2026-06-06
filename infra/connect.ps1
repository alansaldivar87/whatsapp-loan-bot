# Creates the Evolution WhatsApp instance and shows the QR code to scan.
# Run AFTER `docker compose up -d` and once Evolution is healthy.
#
#   pwsh ./infra/connect.ps1
#
# Reads EVOLUTION_API_KEY / EVOLUTION_INSTANCE / EVOLUTION_BASE_URL from .env.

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
$headers  = @{ "apikey" = $apiKey; "Content-Type" = "application/json" }

Write-Host "Evolution: $base   instance: $instance"

# --- 1) Create the instance (ignore 'already exists') ---
$body = @{ instanceName = $instance; integration = "WHATSAPP-BAILEYS"; qrcode = $true } | ConvertTo-Json
try {
    $resp = Invoke-RestMethod -Method Post -Uri "$base/instance/create" -Headers $headers -Body $body
    Write-Host "Instance created."
} catch {
    Write-Host "Create returned an error (likely already exists) — continuing to connect."
}

# --- 1b) Point Evolution's webhook at our app (so inbound messages reach FastAPI) ---
# NOTE: webhook body shape is version-sensitive across Evolution v2.x. If this 400s,
# set it in the Manager UI at $base/manager instead, or we adjust the body together.
$hookBody = @{
    webhook = @{
        enabled         = $true
        url             = $hookUrl
        webhookByEvents = $false
        webhookBase64   = $false
        events          = @("MESSAGES_UPSERT")
    }
} | ConvertTo-Json -Depth 5
try {
    Invoke-RestMethod -Method Post -Uri "$base/webhook/set/$instance" -Headers $headers -Body $hookBody | Out-Null
    Write-Host "Webhook set -> $hookUrl"
} catch {
    Write-Host "WARN: could not set webhook automatically ($($_.Exception.Message))."
    Write-Host "      Set it manually in the Manager UI: $base/manager  (url: $hookUrl, event: MESSAGES_UPSERT)"
}

# --- 2) Fetch the QR and save it as a PNG ---
$qr = Invoke-RestMethod -Method Get -Uri "$base/instance/connect/$instance" -Headers $headers
$b64 = $qr.base64
if (-not $b64) { throw "No QR returned. Instance may already be connected. Check connectionState." }
$b64 = $b64 -replace '^data:image/\w+;base64,', ''
$qrFile = Join-Path $PSScriptRoot "qr.png"
[IO.File]::WriteAllBytes($qrFile, [Convert]::FromBase64String($b64))
Write-Host "QR saved to $qrFile — opening it. Scan with the bot's WhatsApp:"
Write-Host "  WhatsApp > Settings > Linked Devices > Link a Device"
Invoke-Item $qrFile

# --- 3) Poll connection state ---
Write-Host "Waiting for connection..."
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 3
    try {
        $state = Invoke-RestMethod -Method Get -Uri "$base/instance/connectionState/$instance" -Headers $headers
        $s = $state.instance.state
        Write-Host "  state: $s"
        if ($s -eq "open") { Write-Host "Connected. Session is now persisted in the docker volume." ; break }
    } catch { }
}
