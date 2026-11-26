<#
.SYNOPSIS
  Run tools/ci/run_tests.py inside the Linux test image with the repository mounted.

.DESCRIPTION
  For hosts that cannot run the suites natively (e.g. Windows Application Control blocking
  compiled extensions). Test databases/brokers on the host are reached via host.docker.internal.
  ANTHROPIC_API_KEY is read from .env and passed through the environment (never printed).

.EXAMPLE
  ./tools/ci/run_tests_docker.ps1                       # all suites
  ./tools/ci/run_tests_docker.ps1 -Strict               # fail on any skipped test
  ./tools/ci/run_tests_docker.ps1 -Strict -Resume       # after an interruption: rerun only suites not yet passed
  ./tools/ci/run_tests_docker.ps1 -Suite services/memo  # one suite (pytest args after -PytestArgs)
#>
param(
  [switch]$Strict,
  [switch]$Resume,               # reuse suites that passed and whose code is unchanged (after an interrupted run)
  [switch]$Rebuild,
  [string]$Suite = "",
  [string[]]$PytestArgs = @(),
  [string]$Script = "",          # run a repository Python script instead (e.g. tools/eval/model_quality.py)
  [string[]]$ScriptArgs = @()
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$image = "vcos-test-runner:local"

if ($Rebuild -or -not (docker images -q $image)) {
  docker build -q -f "$root\tools\ci\Dockerfile.test" -t $image $root | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "test image build failed" }
}

function Read-EnvValue([string]$name) {
  if (-not (Test-Path "$root\.env")) { return "" }
  $line = Get-Content "$root\.env" | Where-Object { $_ -match "^\s*$name\s*=" } | Select-Object -First 1
  if ($line) { return (($line -split '=', 2)[1]).Trim() } else { return "" }
}
$key = Read-EnvValue "ANTHROPIC_API_KEY"
$env:TAVILY_API_KEY = Read-EnvValue "TAVILY_API_KEY"
# F06 billing (Stripe TEST mode, owner decision 2026-11-26): passed through, never printed
$stripeVars = @("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_PRICE_PRO", "STRIPE_PRICE_LAUNCH")
foreach ($v in $stripeVars) { Set-Item "Env:$v" (Read-EnvValue $v) }
$h = "host.docker.internal"
$envArgs = @(
  "-e", "ANTHROPIC_API_KEY", "-e", "TAVILY_API_KEY",
  "-e", "STRIPE_SECRET_KEY", "-e", "STRIPE_WEBHOOK_SECRET", "-e", "STRIPE_PRICE_PRO", "-e", "STRIPE_PRICE_LAUNCH",
  "-e", "VCOS_LIVE_TESTS=$env:VCOS_LIVE_TESTS",
  "-e", "OLLAMA_BASE_URL=http://${h}:11434",
  "-e", "OTEL_SDK_DISABLED=true",
  "-e", "AWS_ACCESS_KEY_ID=testing", "-e", "AWS_SECRET_ACCESS_KEY=testing",
  "-e", "VCOS_TEST_DATABASE_URL=postgresql+asyncpg://vcosadmin:changeme_dev@${h}:55432/vcos"
)
if ($env:VCOS_TEST_KAFKA_BOOTSTRAP) { $envArgs += @("-e", "VCOS_TEST_KAFKA_BOOTSTRAP=${h}:59092") }
if ($env:VCOS_TEST_QDRANT) { $envArgs += @("-e", "VCOS_TEST_QDRANT=${h}:58333") }
if ($env:VCOS_TEST_NEO4J) { $envArgs += @("-e", "VCOS_TEST_NEO4J=bolt://${h}:57687", "-e", "VCOS_TEST_NEO4J_PASSWORD=$env:VCOS_TEST_NEO4J_PASSWORD") }
if ($env:VCOS_TEST_MAILPIT) { $envArgs += @("-e", "VCOS_TEST_MAILPIT_URL=http://${h}:58025", "-e", "VCOS_TEST_SMTP_HOST=$h", "-e", "VCOS_TEST_SMTP_PORT=52025") }
if ($env:OLLAMA_TIMEOUT_SECONDS) { $envArgs += @("-e", "OLLAMA_TIMEOUT_SECONDS=$env:OLLAMA_TIMEOUT_SECONDS") }   # slow CPU models
if ($env:VCOS_TEST_CLAMAV) { $envArgs += @("-e", "VCOS_TEST_CLAMAV=${h}:53310") }
if ($env:VCOS_TEST_REDIS) { $envArgs += @("-e", "VCOS_TEST_REDIS=redis://${h}:56379/0") }
if ($env:VCOS_TEST_S3) { $envArgs += @("-e", "VCOS_TEST_S3_ENDPOINT=http://${h}:59000", "-e", "VCOS_TEST_S3_KEY=vcostest", "-e", "VCOS_TEST_S3_SECRET=vcostest") }
# Paid-API pause (owner decision 2026-11-19): tests calling Anthropic/Tavily skip as "PAID-API PAUSED"
# (reported as paused, not passed; last real run in evals/live_baseline.json). Unset before deployment.
if ($env:VCOS_PAID_API_PAUSED -eq "1") { $envArgs += @("-e", "VCOS_PAID_API_PAUSED=1") }
# F02-T10 agent end-to-end stack (tools/ci/agent_e2e_stack.ps1)
if ($env:VCOS_TEST_KEYCLOAK) { $envArgs += @("-e", "VCOS_TEST_KEYCLOAK=http://${h}:58080") }
if ($env:VCOS_TEST_AGENT_SERVICES) {
  $envArgs += @("-e", "VCOS_TEST_FINANCIAL_URL=http://${h}:58101", "-e", "VCOS_TEST_PORTFOLIO_URL=http://${h}:58102",
                "-e", "VCOS_TEST_RAG_URL=http://${h}:58103", "-e", "VCOS_TEST_MEMO_URL=http://${h}:58104",
                "-e", "VCOS_TEST_INGESTION_URL=http://${h}:58105")   # F30-NR-23: indexing only via ingestion
}

$env:ANTHROPIC_API_KEY = $key
try {
  if ($Script) {
    docker run --rm @envArgs -v "${root}:/repo" -w "/repo" $image python $Script @ScriptArgs
  } elseif ($Suite) {
    docker run --rm @envArgs -v "${root}:/repo" -w "/repo/$Suite" $image `
      python -m pytest tests -q -p no:cacheprovider --tb=short @PytestArgs
  } else {
    $cmd = @("python", "tools/ci/run_tests.py")
    if ($Strict) { $cmd += "--strict" }
    if ($Resume) { $cmd += "--resume" }
    docker run --rm @envArgs -v "${root}:/repo" $image @cmd
  }
  exit $LASTEXITCODE
} finally {
  Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
  Remove-Item Env:TAVILY_API_KEY -ErrorAction SilentlyContinue
  foreach ($v in $stripeVars) { Remove-Item "Env:$v" -ErrorAction SilentlyContinue }
}
