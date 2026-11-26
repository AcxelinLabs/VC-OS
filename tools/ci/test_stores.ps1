<#
.SYNOPSIS
  Start / stop the throwaway stores that the integration tests need (real Kafka, Qdrant, Neo4j,
  Redis), on the ports tools/ci/run_tests_docker.ps1 expects, and print the env vars to set.

.EXAMPLE
  ./tools/ci/test_stores.ps1 up      # then: $env:VCOS_TEST_KAFKA_BOOTSTRAP=1 ... (printed)
  ./tools/ci/test_stores.ps1 down

  Images match docker-compose.infra.yml. The Neo4j password is a local test value, not a secret.
  Postgres (vcos-migtest, 55432) is started separately; models run in the host's native Ollama (11434, since 2026-11-26).
#>
param([ValidateSet("up", "down")][string]$Action = "up")
$ErrorActionPreference = "Stop"
$neo4jPw = "vcos_neo4j_test_only"
$stores = @(
  @{ name = "vcos-test-kafka"; args = @("-p", "59092:9092",
      "-e", "KAFKA_NODE_ID=1", "-e", "KAFKA_PROCESS_ROLES=broker,controller",
      "-e", "KAFKA_LISTENERS=PLAINTEXT://:9092,CONTROLLER://:9093",
      "-e", "KAFKA_ADVERTISED_LISTENERS=PLAINTEXT://host.docker.internal:59092",
      "-e", "KAFKA_CONTROLLER_LISTENER_NAMES=CONTROLLER",
      "-e", "KAFKA_LISTENER_SECURITY_PROTOCOL_MAP=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT",
      "-e", "KAFKA_CONTROLLER_QUORUM_VOTERS=1@localhost:9093",
      "-e", "KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR=1",
      "-e", "KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR=1", "-e", "KAFKA_TRANSACTION_STATE_LOG_MIN_ISR=1",
      "-e", "KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS=0", "apache/kafka:3.8.0") },
  @{ name = "vcos-test-qdrant"; args = @("-p", "58333:6333", "qdrant/qdrant:v1.20.0") },
  @{ name = "vcos-test-neo4j"; args = @("-p", "57687:7687", "-e", "NEO4J_AUTH=neo4j/$neo4jPw", "neo4j:5.20-community") },
  @{ name = "vcos-test-redis"; args = @("-p", "56379:6379", "redis:7-alpine") },
  # S3-compatible object store for ingestion tests (SeaweedFS S3 API; no AWS keys involved).
  # MinIO images are no longer pullable without a registry login (checked 2026-11-19).
  @{ name = "vcos-test-s3"; args = @("-p", "59000:8333", "chrislusf/seaweedfs:3.68", "server", "-s3", "-dir=/data") },
  # F04: real SMTP server for Keycloak e-mail verification and IAM e-mails (SMTP 52025, API/UI 58025; 51025 is in a Windows-reserved port range)
  @{ name = "vcos-test-mailpit"; args = @("-p", "52025:1025", "-p", "58025:8025", "axllent/mailpit:v1.20.0") },
  # F04/owner decision 2026-11-23: real virus scanner for every upload (clamd 53310). Signatures live in a
  # named volume so they are downloaded once (the ClamAV mirrors rate-limit repeated full downloads).
  @{ name = "vcos-test-clamav"; args = @("-p", "53310:3310", "-v", "vcos-test-clamav-db:/var/lib/clamav",
      "-e", "CLAMD_CONF_StreamMaxLength=100M", "-e", "CLAMD_CONF_MaxFileSize=100M", "-e", "CLAMD_CONF_MaxScanSize=400M",
      "clamav/clamav:1.5.3") }
)

if ($Action -eq "down") {
  foreach ($s in $stores) { docker rm -f $s.name 2>$null | Out-Null }
  "test stores removed"; exit 0
}
foreach ($s in $stores) {
  if (docker ps -q -f "name=^$($s.name)$") { "$($s.name): already running"; continue }
  docker rm -f $s.name 2>$null | Out-Null
  docker run -d --name $s.name @($s.args) | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "failed to start $($s.name)" }
  "$($s.name): started"
}
# wait until each store accepts connections (Neo4j takes the longest)
$checks = @{ 59092 = "kafka"; 58333 = "qdrant"; 57687 = "neo4j"; 56379 = "redis"; 59000 = "s3 (seaweedfs)"; 58025 = "mailpit" }
foreach ($port in $checks.Keys) {
  $ok = $false
  for ($i = 0; $i -lt 60 -and -not $ok; $i++) {
    $ok = (Test-NetConnection -ComputerName localhost -Port $port -WarningAction SilentlyContinue).TcpTestSucceeded
    if (-not $ok) { Start-Sleep -Seconds 2 }
  }
  "$($checks[$port]) on ${port}: $(if ($ok) {'ready'} else {'NOT READY'})"
}
if ((docker logs vcos-test-neo4j 2>&1 | Select-String -Pattern "Started." -Quiet) -eq $false) { Start-Sleep -Seconds 10 }
# ClamAV answers only after the signatures are loaded (first start downloads them: several minutes)
$clam = $false
for ($i = 0; $i -lt 90 -and -not $clam; $i++) {
  docker exec vcos-test-clamav clamdcheck.sh 2>$null | Out-Null
  $clam = ($LASTEXITCODE -eq 0)
  if (-not $clam) { Start-Sleep -Seconds 5 }
}
"clamav on 53310: $(if ($clam) {'ready'} else {'NOT READY (signature download still running? docker logs vcos-test-clamav)'})"
@"
Set these before tools/ci/run_tests_docker.ps1:
  `$env:VCOS_TEST_KAFKA_BOOTSTRAP='1'; `$env:VCOS_TEST_QDRANT='1'; `$env:VCOS_TEST_NEO4J='1'; `$env:VCOS_TEST_REDIS='1'; `$env:VCOS_TEST_S3='1'; `$env:VCOS_TEST_MAILPIT='1'; `$env:VCOS_TEST_CLAMAV='1'; `$env:VCOS_TEST_NEO4J_PASSWORD='$neo4jPw'
"@
