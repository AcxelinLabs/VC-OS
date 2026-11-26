<#
.SYNOPSIS
  Start / stop the real services the end-to-end tests call:
  - F02-T10 agent guard: Keycloak with the project realm (infrastructure/keycloak/realm-export.json)
    and the financial + portfolio services;
  - F19-NR-20 usage & cost: the eval service (usage consumer + /v1/usage/weekly);
  - F02-T08 cross-tenant canary suite: the rag and memo services, with the test-only per-tenant
    canaries of tools/ci/e2e_canaries.json in VCOS_GUARD_CANARIES (memo calls rag and financial
    with the caller's token).
  All run under uvicorn in the Linux test image on the test Postgres; rag also uses the test Qdrant
  (58333, collection vc_documents_e2e), Redis (56379) and the host's native Ollama (11434) — start
  tools/ci/test_stores.ps1 first.

.EXAMPLE
  ./tools/ci/agent_e2e_stack.ps1 up      # prints the env vars to set
  ./tools/ci/agent_e2e_stack.ps1 down

  Needs the test Postgres (vcos-migtest, 55432) with migrations applied. Service DB passwords are the test values the
  suites provision ("<service>_test_only"); the realm's demo users/secret are its seed values.
#>
param([ValidateSet("up", "down")][string]$Action = "up")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$image = "vcos-test-runner:local"
$h = "host.docker.internal"
$names = @("vcos-test-keycloak", "vcos-test-financial", "vcos-test-portfolio", "vcos-test-rag", "vcos-test-memo",
           "vcos-test-ingestion", "vcos-test-approval", "vcos-test-agent-runtime", "vcos-test-eval", "vcos-test-iam")

if ($Action -eq "down") { docker rm -f @names 2>$null | Out-Null; "agent e2e stack removed"; exit 0 }
docker rm -f @names 2>$null | Out-Null

# 1. Keycloak (dev mode, in-memory DB, project realm imported)
docker run -d --name vcos-test-keycloak -p 58080:8080 -e KEYCLOAK_ADMIN=admin -e KEYCLOAK_ADMIN_PASSWORD=admin `
  -e "KC_SMTP_HOST=$h" -e "KC_SMTP_PORT=52025" `
  -v "${root}\infrastructure\keycloak\realm-export.json:/opt/keycloak/data/import/realm-export.json:ro" `
  -v "${root}\infrastructure\keycloak\themes\vcos:/opt/keycloak/themes/vcos:ro" `
  quay.io/keycloak/keycloak:24.0.4 start-dev --import-realm | Out-Null

# 2. Least-privilege DB roles (idempotent), same test passwords the suites use
docker run --rm -v "${root}:/repo" -w /repo `
  -e "VCOS_TEST_DATABASE_URL=postgresql+asyncpg://vcosadmin:changeme_dev@${h}:55432/vcos" $image python -c @"
import asyncio, os
from sqlalchemy.ext.asyncio import create_async_engine
from shared.db.provision import provision
from shared.db.roles import SERVICE_TABLES
async def main():
    e = create_async_engine(os.environ['VCOS_TEST_DATABASE_URL'])
    async with e.begin() as c:
        await provision(c, 'owner_test_only', {s: s.replace('-', '_') + '_test_only' for s in SERVICE_TABLES})
    await e.dispose()
asyncio.run(main())
print('roles provisioned')
"@
if ($LASTEXITCODE -ne 0) { throw "provisioning failed" }

# 3. Real services (uvicorn), verifying tokens against the Keycloak above. The services import the
#    model router at start-up, so they get ANTHROPIC_API_KEY from .env (passed by name, never printed).
$keyLine = Get-Content "$root\.env" | Where-Object { $_ -match "^\s*ANTHROPIC_API_KEY\s*=" } | Select-Object -First 1
if (-not $keyLine) { throw "ANTHROPIC_API_KEY missing in .env — ask the owner (R-EV-07)" }
$env:ANTHROPIC_API_KEY = (($keyLine -split "=", 2)[1]).Trim()
# Test-only canaries (F02-T08), passed by name; "_comment" is not a tenant and is dropped.
$canaryFile = Get-Content "$root\tools\ci\e2e_canaries.json" -Raw | ConvertFrom-Json
$canaryFile.PSObject.Properties.Remove("_comment")
$env:VCOS_GUARD_CANARIES = $canaryFile | ConvertTo-Json -Compress
# F29: the IAM service-account secret of the LOCAL dev realm (seed value in realm-export.json), by name
$realmJson = Get-Content "$root\infrastructure\keycloak\realm-export.json" -Raw | ConvertFrom-Json
$env:KEYCLOAK_ADMIN_CLIENT_SECRET = ($realmJson.clients | Where-Object clientId -eq "vcos-iam-admin").secret
$svc = @{ financial = 58101; portfolio = 58102; rag = 58103; memo = 58104
         ingestion = 58105; approval = 58106; "agent-runtime" = 58107; eval = 58108; iam = 58109 }
$uiBucket = "vcos-ui-e2e"
$extra = @{
  financial = @(); portfolio = @()
  rag = @("-e", "KAFKA_BOOTSTRAP_SERVERS=${h}:59092", "-e", "QDRANT_HOST=$h", "-e", "QDRANT_PORT=58333", "-e", "QDRANT_COLLECTION=vc_documents_e2e",
          "-e", "REDIS_URL=redis://${h}:56379/0", "-e", "OLLAMA_BASE_URL=http://${h}:11434")
  memo = @("-e", "KAFKA_BOOTSTRAP_SERVERS=${h}:59092", "-e", "RAG_SERVICE_URL=http://${h}:58103", "-e", "FINANCIAL_SERVICE_URL=http://${h}:58101",
           "-e", "SCREENING_SERVICE_URL=http://${h}:58199", "-e", "MARKET_SERVICE_URL=http://${h}:58199",
           # F05: founder feedback on self-hosted models uses the test Ollama; F06: quota checks in IAM
           "-e", "OLLAMA_BASE_URL=http://${h}:11434", "-e", "IAM_SERVICE_URL=http://${h}:58109")
  # UI end-to-end (F02-T05/T06/T10): uploads go browser -> S3-compatible store (presigned for
  # localhost), ingestion and approval exchange events over the test Kafka.
  ingestion = @("-e", "KAFKA_BOOTSTRAP_SERVERS=${h}:59092", "-e", "AWS_ENDPOINT_URL=http://${h}:59000",
                "-e", "AWS_PUBLIC_ENDPOINT_URL=http://localhost:59000", "-e", "S3_BUCKET_NAME=$uiBucket",
                "-e", "AWS_ACCESS_KEY_ID=vcostest", "-e", "AWS_SECRET_ACCESS_KEY=vcostest",
                # every upload is virus-scanned (owner decision 2026-11-23): the test ClamAV (test_stores.ps1)
                "-e", "CLAMAV_HOST=$h", "-e", "CLAMAV_PORT=53310")
  approval = @("-e", "KAFKA_BOOTSTRAP_SERVERS=${h}:59092")
  # F19-NR-20: usage records (vc.llm.usage) -> weekly per-tenant cost report
  eval = @("-e", "KAFKA_BOOTSTRAP_SERVERS=${h}:59092", "-e", "OTEL_ENABLED=false")
  # F29 administration console: Keycloak Admin REST (service account), notifications consumer
  iam = @("-e", "KAFKA_BOOTSTRAP_SERVERS=${h}:59092", "-e", "OTEL_ENABLED=false", "-e", "KEYCLOAK_ADMIN_CLIENT_SECRET",
          "-e", "SMTP_HOST=$h", "-e", "SMTP_PORT=52025")
  "agent-runtime" = @("-e", "KAFKA_BOOTSTRAP_SERVERS=${h}:59092", "-e", "FINANCIAL_SERVICE_URL=http://${h}:58101",
                      "-e", "PORTFOLIO_SERVICE_URL=http://${h}:58102", "-e", "MEMO_SERVICE_URL=http://${h}:58104",
                      "-e", "SCREENING_SERVICE_URL=http://${h}:58199", "-e", "RISK_SERVICE_URL=http://${h}:58199",
                      "-e", "MARKET_INTEL_SERVICE_URL=http://${h}:58199")
}
# the UI test bucket on the S3-compatible test store (tools/ci/test_stores.ps1)
docker run --rm -e AWS_ACCESS_KEY_ID=vcostest -e AWS_SECRET_ACCESS_KEY=vcostest $image python -c @"
import boto3
s3 = boto3.client('s3', endpoint_url='http://${h}:59000', region_name='us-east-1')
try:
    s3.create_bucket(Bucket='$uiBucket')
except Exception as exc:
    if 'Bucket' not in type(exc).__name__ and 'exist' not in str(exc).lower():
        raise
print('bucket ready')
"@
foreach ($name in $svc.Keys) {
  $role = "svc_" + $name.Replace("-", "_"); $pw = $name.Replace("-", "_") + "_test_only"
  $svcArgs = $extra[$name]
  docker run -d --name "vcos-test-$name" -p "$($svc[$name]):8000" -v "${root}:/repo" -w "/repo/services/$name" `
    -e "DATABASE_URL=postgresql+asyncpg://${role}:${pw}@${h}:55432/vcos" -e "KEYCLOAK_URL=http://${h}:58080" `
    -e OTEL_SDK_DISABLED=true -e PYTHONPATH=/repo -e ANTHROPIC_API_KEY -e VCOS_GUARD_CANARIES @svcArgs $image `
    python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 | Out-Null
}
Remove-Item Env:ANTHROPIC_API_KEY, Env:VCOS_GUARD_CANARIES, Env:KEYCLOAK_ADMIN_CLIENT_SECRET -ErrorAction SilentlyContinue

# wait for readiness
function Wait-Http([string]$url, [int]$seconds) {
  $deadline = (Get-Date).AddSeconds($seconds)
  while ((Get-Date) -lt $deadline) {
    try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 $url | Out-Null; return $true } catch { Start-Sleep 3 }
  }
  return $false
}
"keycloak:  $(if (Wait-Http 'http://localhost:58080/realms/vc-os' 240) {'ready'} else {'NOT READY'})"
foreach ($name in $svc.Keys) { "${name}: $(if (Wait-Http "http://localhost:$($svc[$name])/health" 120) {'ready'} else {'NOT READY'})" }
@"
Set before tools/ci/run_tests_docker.ps1:
  `$env:VCOS_TEST_KEYCLOAK='1'; `$env:VCOS_TEST_AGENT_SERVICES='1'
Frontend against this stack (tools/ci/ui_e2e.ps1 sets these):
  NEXT_PUBLIC_KEYCLOAK_URL=http://localhost:58080  <SERVICE>_SERVICE_URL=http://localhost:<port> (ports above)
"@
