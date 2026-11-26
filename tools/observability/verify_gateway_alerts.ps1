<#
.SYNOPSIS
  Prove the F19 gateway / usage alerts fire in a REAL Prometheus on REAL events, and that the
  provisioned Grafana dashboard shows the gateway panels (R-EV-08). Calls NO paid API.
  Also the F29 console alerts: real Keycloak admin failures and a real tenant-policy read failure,
  and the F07 memo alerts: a real PDF export failure and a real ignored approval decision.

.DESCRIPTION
  1. Runs tools/observability/emit_gateway_events.py in the Linux test image: a real routing-policy
     denial (personal data, no self-hosted model at the quality floor), a real failed usage-record
     publish (unreachable broker) and one real local Ollama call; it serves /metrics.
  2. Starts prom/prometheus:v2.52.0 with the shipped rules and Grafana with the shipped provisioning.
  3. Waits until VcosGatewayQualityFloorUnmet and VcosUsageRecordsDropped are FIRING, checks the
     dashboard's gateway panels and a datasource query, writes a content-free record to
     evals/observability/gateway-alerts-<date>.json, then removes everything.
  Alerts with a `for:` window (fallbacks, escalations) are covered by the promtool tests.
#>
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$net = "vcos-gwcheck"; $src = "vcos-gw-src"; $prom = "vcos-gw-prom"; $graf = "vcos-gw-grafana"
$expected = @("VcosGatewayQualityFloorUnmet", "VcosUsageRecordsDropped", "VcosKeycloakAdminFailing", "VcosTenantPolicyReadFailing", "VcosRetentionRunFailed",
              "VcosMemoExportFailing", "VcosMemoDecisionsIgnored", "VcosAntivirusUnavailable", "VcosMalwareUploadRefused",
              "VcosBillingWebhookRejected")

$cfgDir = Join-Path $env:TEMP "vcos-gwcheck"
New-Item -ItemType Directory -Force $cfgDir | Out-Null
@"
global:
  scrape_interval: 2s
  evaluation_interval: 2s
rule_files:
  - /etc/prometheus/rules/*.rules.yml
scrape_configs:
  - job_name: gateway-check
    static_configs:
      - targets: ["${src}:8000"]
"@ | Set-Content -Encoding ascii "$cfgDir\prometheus.yml"

function Remove-All { docker rm -f $src $prom $graf 2>$null | Out-Null; docker network rm $net 2>$null | Out-Null }
Remove-All
try {
  docker network create $net | Out-Null
  # F29 console events need the test Postgres (vcos-migtest) and Keycloak (tools/ci/agent_e2e_stack.ps1)
  docker run -d --name $src --network $net -e OTEL_SDK_DISABLED=true `
    -e "OLLAMA_BASE_URL=http://host.docker.internal:11434" -e "VCOS_TEST_KEYCLOAK=http://host.docker.internal:58080" `
    -e "VCOS_TEST_DATABASE_URL=postgresql+asyncpg://vcosadmin:changeme_dev@host.docker.internal:55432/vcos" `
    -e "VCOS_TEST_CLAMAV=host.docker.internal:53310" `
    -v "${root}:/repo" -w /repo `
    vcos-test-runner:local python tools/observability/emit_gateway_events.py --serve-seconds 400 --with-ollama --with-console --with-memo --with-antivirus --with-billing | Out-Null
  # alias "prometheus": the provisioned Grafana datasource points at http://prometheus:9090
  docker run -d --name $prom --network $net --network-alias prometheus -p 59091:9090 `
    -v "${cfgDir}\prometheus.yml:/etc/prometheus/prometheus.yml:ro" `
    -v "${root}\infrastructure\docker\prometheus\rules:/etc/prometheus/rules:ro" prom/prometheus:v2.52.0 | Out-Null
  $gpw = [guid]::NewGuid().ToString("N")   # throwaway admin password for this check only
  $env:GF_SECURITY_ADMIN_PASSWORD = $gpw
  docker run -d --name $graf --network $net -p 53002:3000 -e GF_SECURITY_ADMIN_PASSWORD `
    -v "${root}\infrastructure\docker\grafana\provisioning:/etc/grafana/provisioning:ro" grafana/grafana:10.4.2 | Out-Null

  $deadline = (Get-Date).AddSeconds(240); $firing = @()
  while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 5
    try { $alerts = (Invoke-RestMethod "http://localhost:59091/api/v1/alerts").data.alerts } catch { continue }
    $firing = @($alerts | Where-Object { $_.state -eq "firing" -and $expected -contains $_.labels.alertname })
    $names = @($firing | ForEach-Object { $_.labels.alertname } | Sort-Object -Unique)
    if (@($expected | Where-Object { $names -notcontains $_ }).Count -eq 0) { break }
  }
  "--- emitter"; docker logs $src 2>&1 | Select-String -Pattern "^events|metrics on|Traceback|Error" | ForEach-Object { $_.Line }
  "--- firing alerts (real Prometheus)"
  $rows = $firing | ForEach-Object {
    [ordered]@{ alert = $_.labels.alertname; severity = $_.labels.severity; task_type = $_.labels.task_type
                reason = $_.labels.reason; activeAt = $_.activeAt } }
  $rows | ForEach-Object { "{0,-30} {1,-9} task={2} reason={3}" -f $_.alert, $_.severity, $_.task_type, $_.reason }

  $auth = @{ Authorization = "Basic " + [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("admin:$gpw")) }
  $grafana = [ordered]@{ gateway_panels = 0; decisions_series = 0 }
  for ($i = 0; $i -lt 24; $i++) {
    try {
      $d = Invoke-RestMethod -Headers $auth "http://localhost:53002/api/dashboards/uid/vcos-ai-guardrails"
      $grafana.gateway_panels = @($d.dashboard.panels | Where-Object { ($_.targets.expr -join " ") -match "vcos_(gateway|llm_cost|llm_tokens|tool_cost|usage_records)" }).Count
      $body = @{ queries = @(@{ refId = "A"; datasource = @{ uid = "vcos-prometheus" }; expr = 'vcos_gateway_decisions_total'; instant = $true })
                 from = "now-5m"; to = "now" } | ConvertTo-Json -Depth 6
      $q = Invoke-RestMethod -Method Post -Headers $auth -ContentType "application/json" -Body $body "http://localhost:53002/api/ds/query"
      $grafana.decisions_series = @($q.results.A.frames).Count
      if ($grafana.gateway_panels -ge 5 -and $grafana.decisions_series -gt 0) { break }
    } catch { }
    Start-Sleep -Seconds 5
  }
  "--- grafana: gateway panels=$($grafana.gateway_panels) decision series via datasource=$($grafana.decisions_series)"
  $names = @($firing | ForEach-Object { $_.labels.alertname } | Sort-Object -Unique)
  $missing = @($expected | Where-Object { $names -notcontains $_ })
  $record = [ordered]@{ date = (Get-Date -Format "yyyy-MM-dd"); prometheus = "prom/prometheus:v2.52.0"; paid_api_calls = 0
                        rules = "infrastructure/docker/prometheus/rules/vcos-ai.rules.yml"
                        expected = $expected; firing = $rows; missing = $missing; grafana = $grafana
                        passed = ($missing.Count -eq 0 -and $grafana.gateway_panels -ge 5 -and $grafana.decisions_series -gt 0) }
  $out = Join-Path $root "evals\observability\gateway-alerts-$($record.date).json"
  New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null
  $record | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 $out
  if (-not $record.passed) { "FAILED: missing alerts [$($missing -join ', ')], grafana $($grafana | ConvertTo-Json -Compress)"; exit 1 }
  "GATEWAY ALERTS FIRING + DASHBOARD OK -> $out"
} finally {
  Remove-All
  Remove-Item Env:GF_SECURITY_ADMIN_PASSWORD -ErrorAction SilentlyContinue
}
