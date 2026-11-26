<#
.SYNOPSIS
  Frontend verification: type-check, component tests (Vitest), production build, and browser
  end-to-end tests (Playwright) against the REAL stack.

.DESCRIPTION
  Needs the stores and the e2e stack: ./tools/ci/test_stores.ps1 up; ./tools/ci/agent_e2e_stack.ps1 up
  (Keycloak 58080; financial 58101, portfolio 58102, rag 58103, memo 58104, ingestion 58105,
  approval 58106, agent-runtime 58107, eval 58108; Postgres vcos-migtest; Kafka; S3-compatible store).
  Playwright starts the app on http://localhost:3001 (3000 is often taken by Grafana).
  No test calls a paid model API (memos are seeded; the exercised workflow calls no model).
#>
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Push-Location (Join-Path $root "frontend")
try {
  foreach ($port in 58080, 58101, 58104, 58105, 58106, 58107, 58108, 58109) {
    if (-not (Test-NetConnection localhost -Port $port -WarningAction SilentlyContinue).TcpTestSucceeded) {
      throw "service on port $port is not running - start tools/ci/agent_e2e_stack.ps1 up"
    }
  }
  "--- type-check"; npx tsc --noEmit; if ($LASTEXITCODE) { throw "type-check failed" }
  "--- component tests"; npx vitest run; if ($LASTEXITCODE) { throw "component tests failed" }
  "--- production build"; npx next build | Select-Object -Last 3; if ($LASTEXITCODE) { throw "build failed" }
  "--- browser e2e (real stack)"; npx playwright test; if ($LASTEXITCODE) { throw "browser tests failed" }
  "UI VERIFICATION PASSED"
} finally {
  Pop-Location
}
