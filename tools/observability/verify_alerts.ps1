<#
.SYNOPSIS
  Prove the AI alert rules fire in a REAL Prometheus on REAL guard / web-search events (R-EV-08).

.DESCRIPTION
  1. Starts tools/observability/emit_guard_events.py in the Linux test image (real guard, real
     Claude, real Tavily) on a private Docker network; it serves /metrics.
  2. Starts prom/prometheus:v2.52.0 (same image as docker-compose.infra.yml) scraping it every 2 s
     with the shipped rule file infrastructure/docker/prometheus/rules/vcos-ai.rules.yml.
  3. Polls /api/v1/alerts until the expected alerts are FIRING (timeout 180 s), writes a
     content-free record to evals/observability/alerts-<date>.json, then removes everything.
  Keys are read from .env and passed by name only (never printed).
  Alerts with a `for:` window (calls failing, retries, latency) are covered by promtool tests.
#>
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$net = "vcos-alertcheck"; $src = "vcos-alert-src"; $prom = "vcos-alert-prom"; $graf = "vcos-alert-grafana"
$expected = @("VcosGuardBlockedContent", "VcosGuardCrossTenantSignal", "VcosGuardInjectionDetected",
              "VcosWebSearchNoKey", "VcosWebSearchErrors", "VcosAgentActionBlocked", "VcosHiddenTextInDocument")

function Read-EnvValue([string]$name) {
  $line = Get-Content "$root\.env" | Where-Object { $_ -match "^\s*$name\s*=" } | Select-Object -First 1
  if ($line) { return (($line -split '=', 2)[1]).Trim() } else { return "" }
}
$env:ANTHROPIC_API_KEY = Read-EnvValue "ANTHROPIC_API_KEY"
if (-not $env:ANTHROPIC_API_KEY) { throw "ANTHROPIC_API_KEY missing in .env — ask the owner (R-EV-07)" }

$cfgDir = Join-Path $env:TEMP "vcos-alertcheck"
New-Item -ItemType Directory -Force $cfgDir | Out-Null
@"
global:
  scrape_interval: 2s
  evaluation_interval: 2s
rule_files:
  - /etc/prometheus/rules/*.rules.yml
scrape_configs:
  - job_name: alert-check
    static_configs:
      - targets: ["${src}:8000"]
"@ | Set-Content -Encoding ascii "$cfgDir\prometheus.yml"

function Remove-All { docker rm -f $src $prom $graf 2>$null | Out-Null; docker network rm $net 2>$null | Out-Null }
Remove-All
try {
  docker network create $net | Out-Null
  docker run -d --name $src --network $net -e ANTHROPIC_API_KEY -e OTEL_SDK_DISABLED=true `
    -e "OLLAMA_BASE_URL=http://host.docker.internal:11434" -v "${root}:/repo" -w /repo `
    vcos-test-runner:local python tools/observability/emit_guard_events.py --serve-seconds 400 | Out-Null
  docker run -d --name $prom --network $net --network-alias prometheus -p 59090:9090 `
    -v "${cfgDir}\prometheus.yml:/etc/prometheus/prometheus.yml:ro" `
    -v "${root}\infrastructure\docker\prometheus\rules:/etc/prometheus/rules:ro" prom/prometheus:v2.52.0 | Out-Null
  # Grafana with the shipped provisioning (datasource + dashboard), same image as compose
  $gpw = [guid]::NewGuid().ToString("N")   # throwaway admin password for this check only
  $env:GF_SECURITY_ADMIN_PASSWORD = $gpw
  docker run -d --name $graf --network $net -p 53001:3000 -e GF_SECURITY_ADMIN_PASSWORD `
    -v "${root}\infrastructure\docker\grafana\provisioning:/etc/grafana/provisioning:ro" grafana/grafana:10.4.2 | Out-Null

  $deadline = (Get-Date).AddSeconds(180); $firing = @()
  while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 5
    try { $alerts = (Invoke-RestMethod "http://localhost:59090/api/v1/alerts").data.alerts } catch { continue }
    $firing = @($alerts | Where-Object { $_.state -eq "firing" })
    $names = @($firing | ForEach-Object { $_.labels.alertname } | Sort-Object -Unique)
    if (@($expected | Where-Object { $names -notcontains $_ }).Count -eq 0) { break }
  }
  "--- emitter"; docker logs $src 2>&1 | Select-String -Pattern "^events|metrics on|Error|Traceback" | ForEach-Object { $_.Line }
  "--- firing alerts (real Prometheus)"
  $rows = $firing | ForEach-Object {
    [ordered]@{ alert = $_.labels.alertname; severity = $_.labels.severity; purpose = $_.labels.purpose
                guard = $_.labels.guard; code = $_.labels.code; status = $_.labels.status; activeAt = $_.activeAt } }
  $rows | ForEach-Object { "{0,-28} {1,-9} purpose={2} {3}{4}" -f $_.alert, $_.severity, $_.purpose, $_.code, $_.status }
  # Grafana: provisioned dashboard exists and its datasource returns the firing alerts
  $auth = @{ Authorization = "Basic " + [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("admin:$gpw")) }
  $grafana = [ordered]@{ dashboard = $false; datasource_firing_series = 0 }
  for ($i = 0; $i -lt 24; $i++) {
    try {
      $d = Invoke-RestMethod -Headers $auth "http://localhost:53001/api/dashboards/uid/vcos-ai-guardrails"
      $grafana.dashboard = ($d.dashboard.panels.Count -ge 6)
      $body = @{ queries = @(@{ refId = "A"; datasource = @{ uid = "vcos-prometheus" }; expr = 'ALERTS{alertstate="firing",alertname=~"Vcos.*"}'; instant = $true })
                 from = "now-5m"; to = "now" } | ConvertTo-Json -Depth 6
      $q = Invoke-RestMethod -Method Post -Headers $auth -ContentType "application/json" -Body $body "http://localhost:53001/api/ds/query"
      $grafana.datasource_firing_series = @($q.results.A.frames).Count
      if ($grafana.dashboard -and $grafana.datasource_firing_series -gt 0) { break }
    } catch { }
    Start-Sleep -Seconds 5
  }
  "--- grafana: dashboard provisioned=$($grafana.dashboard) firing series via datasource=$($grafana.datasource_firing_series)"
  $names = @($firing | ForEach-Object { $_.labels.alertname } | Sort-Object -Unique)
  $missing = @($expected | Where-Object { $names -notcontains $_ })
  $record = [ordered]@{ date = (Get-Date -Format "yyyy-MM-dd"); prometheus = "prom/prometheus:v2.52.0"
                        rules = "infrastructure/docker/prometheus/rules/vcos-ai.rules.yml"
                        expected = $expected; firing = $rows; missing = $missing; grafana = $grafana
                        passed = ($missing.Count -eq 0 -and $grafana.dashboard -and $grafana.datasource_firing_series -gt 0) }
  $out = Join-Path $root "evals\observability\alerts-$($record.date).json"
  New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null
  $record | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 $out
  if (-not $record.passed) { "FAILED: missing alerts [$($missing -join ', ')], grafana $($grafana | ConvertTo-Json -Compress)"; exit 1 }
  "ALL EXPECTED ALERTS FIRING -> $out"
} finally {
  Remove-All
  Remove-Item Env:ANTHROPIC_API_KEY, Env:GF_SECURITY_ADMIN_PASSWORD -ErrorAction SilentlyContinue
}
