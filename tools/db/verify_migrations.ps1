<#
.SYNOPSIS
  F01-T02/T05 verification: run every service's Alembic migrations against a fresh Postgres 16
  container and check the result. Creates and removes its own container (vcos-migtest,
  port 55432); never touches the docker-compose volumes.

.USAGE
  powershell -File tools/db/verify_migrations.ps1 [-Python .venv\Scripts\python.exe] [-KeepContainer]
#>
param(
  [string]$Python = (Join-Path $PSScriptRoot "..\..\.venv\Scripts\python.exe"),
  [switch]$KeepContainer
)
$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$init = Join-Path $root "infrastructure\docker\postgres\init.sql"
$name = "vcos-migtest"
$failures = 0

function Psql([string]$sql) { docker exec $name psql -U vcosadmin -d vcos -tAc $sql }
function Step([string]$label, [scriptblock]$body) {
  $ok = & $body
  if ($ok) { "PASS  $label" } else { "FAIL  $label"; $script:failures++ }
}

docker rm -f $name 2>$null | Out-Null
docker run -d --name $name -p 55432:5432 -e POSTGRES_USER=vcosadmin -e POSTGRES_PASSWORD=changeme_dev `
  -e POSTGRES_DB=vcos -v "${init}:/docker-entrypoint-initdb.d/init.sql:ro" postgres:16-alpine | Out-Null
$deadline = (Get-Date).AddMinutes(3)
do { Start-Sleep -Seconds 2; $ready = docker exec $name pg_isready -U vcosadmin -d vcos 2>$null } `
  until (($ready -match "accepting") -or (Get-Date) -gt $deadline)
Start-Sleep -Seconds 2   # init.sql runs, then the server restarts once

$env:DATABASE_URL = "postgresql+asyncpg://vcosadmin:changeme_dev@localhost:55432/vcos"
$services = Get-ChildItem (Join-Path $root "services") -Directory | Where-Object { Test-Path (Join-Path $_.FullName "alembic.ini") }

function Alembic([string[]]$alembicArgs) {
  $results = @()
  foreach ($s in $services) {
    Push-Location $s.FullName
    $out = & $Python -m alembic @alembicArgs 2>&1
    $results += [pscustomobject]@{ Service = $s.Name; Code = $LASTEXITCODE; Out = ($out -join "`n") }
    Pop-Location
  }
  return $results
}
function TableCount { [int](Psql "select count(*) from information_schema.tables where table_schema='public' and table_name not like 'alembic_version_%'") }
function VersionCount { [int](Psql "select count(*) from information_schema.tables where table_schema='public' and table_name like 'alembic_version_%'") }

"Services with alembic.ini: $($services.Count)"
$up = Alembic @("upgrade", "head")
$up | Where-Object Code -ne 0 | ForEach-Object { "  upgrade error in $($_.Service):`n$($_.Out)" }
Step "upgrade head succeeds for all $($services.Count) services" { ($up | Where-Object Code -ne 0).Count -eq 0 }
$t = TableCount; $v = VersionCount
Step "31 application tables created (found $t)" { $t -eq 31 }
Step "$($services.Count) per-service version tables (found $v)" { $v -eq $services.Count }

# F01-T05: every tenant table has RLS enabled + forced + the tenant_isolation policy.
# Same predicate as shared/db/rls.py UNPROTECTED_TENANT_TABLES_SQL.
$unprotectedSql = @"
SELECT coalesce(string_agg(c.relname, ','), '') FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'public'
WHERE c.relkind = 'r'
  AND EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attname = 'tenant_id' AND NOT a.attisdropped)
  AND NOT (c.relrowsecurity AND c.relforcerowsecurity AND EXISTS (
        SELECT 1 FROM pg_policies p WHERE p.schemaname = 'public' AND p.tablename = c.relname
          AND p.policyname = 'tenant_isolation' AND p.cmd = 'ALL'
          AND p.qual LIKE '%app.current_tenant%' AND p.with_check LIKE '%app.current_tenant%'))
"@
$unprotected = (Psql ($unprotectedSql -replace "`r?`n", " ")).Trim()
$policies = [int](Psql "select count(*) from pg_policies where schemaname='public' and policyname='tenant_isolation'")
Step "RLS enabled + forced + tenant_isolation policy on all tenant tables (unprotected: '$unprotected', policies: $policies)" { ($unprotected -eq "") -and ($policies -eq 31) }

$check = Alembic @("check")
$check | Where-Object Code -ne 0 | ForEach-Object { "  check drift in $($_.Service):`n$($_.Out)" }
Step "alembic check: no drift and no foreign-table drops in any service" { ($check | Where-Object Code -ne 0).Count -eq 0 }

$again = Alembic @("upgrade", "head")
Step "second upgrade is a no-op (tables still 31)" { (($again | Where-Object Code -ne 0).Count -eq 0) -and ((TableCount) -eq 31) }

# Downgrade every service to the revision just before its *_tenant_rls.py migration.
$stepDown = @()
foreach ($s in $services) {
  $rlsFile = Get-ChildItem (Join-Path $s.FullName "alembic\versions") -Filter "*_tenant_rls.py" | Select-Object -First 1
  if (-not $rlsFile) { $stepDown += [pscustomobject]@{ Service = $s.Name; Code = 1; Out = "no tenant_rls migration" }; continue }
  $target = ([regex]::Match((Get-Content $rlsFile.FullName -Raw), "down_revision: Union\[str, None\] = '([0-9a-f]+)'")).Groups[1].Value
  Push-Location $s.FullName
  $out = & $Python -m alembic downgrade $target 2>&1
  $stepDown += [pscustomobject]@{ Service = $s.Name; Code = $LASTEXITCODE; Out = ($out -join "`n") }
  Pop-Location
}
$stepDown | Where-Object Code -ne 0 | ForEach-Object { "  rls downgrade error in $($_.Service):`n$($_.Out)" }
$rlsLeft = [int](Psql "select count(*) from pg_class c join pg_namespace n on n.oid=c.relnamespace and n.nspname='public' where c.relkind='r' and (c.relrowsecurity or c.relforcerowsecurity)")
$polLeft = [int](Psql "select count(*) from pg_policies where schemaname='public'")
Step "downgrade below tenant_rls removes RLS and policies, keeps tables (rls tables: $rlsLeft, policies: $polLeft)" { (($stepDown | Where-Object Code -ne 0).Count -eq 0) -and ($rlsLeft -eq 0) -and ($polLeft -eq 0) -and ((TableCount) -eq 31) }
$stepUp = Alembic @("upgrade", "head")
Step "upgrade head re-applies RLS (unprotected: '$((Psql ($unprotectedSql -replace "`r?`n", " ")).Trim())')" { (($stepUp | Where-Object Code -ne 0).Count -eq 0) -and ((Psql ($unprotectedSql -replace "`r?`n", " ")).Trim() -eq "") }

$down = Alembic @("downgrade", "base")
$down | Where-Object Code -ne 0 | ForEach-Object { "  downgrade error in $($_.Service):`n$($_.Out)" }
$t = TableCount
Step "downgrade base removes all application tables (found $t)" { (($down | Where-Object Code -ne 0).Count -eq 0) -and ($t -eq 0) }

$up2 = Alembic @("upgrade", "head")
Step "re-upgrade after downgrade restores 31 tables" { (($up2 | Where-Object Code -ne 0).Count -eq 0) -and ((TableCount) -eq 31) }

if (-not $KeepContainer) { docker rm -f $name | Out-Null; "container $name removed" }
"RESULT: $failures failure(s)"
exit $failures
