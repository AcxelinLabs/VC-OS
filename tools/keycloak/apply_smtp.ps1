<#
.SYNOPSIS
  Apply the e-mail (SMTP) settings from .env to the RUNNING compose Keycloak realm "vc-os", so verification
  e-mails reach real mailboxes instead of the local Mailpit inbox (added 2026-11-26).

.DESCRIPTION
  Keycloak stores the realm in Postgres and imports realm-export.json only when the realm does not exist, so a
  changed .env does not reach an existing realm by itself. This script reads KC_SMTP_HOST, KC_SMTP_PORT,
  KC_SMTP_FROM, KC_SMTP_AUTH, KC_SMTP_USER, KC_SMTP_PASSWORD, KC_SMTP_SSL, KC_SMTP_STARTTLS from .env and
  updates the realm through kcadm (JSON on stdin: the password is never on a command line or printed).
  With no KC_SMTP_HOST in .env it restores the local Mailpit settings.

.EXAMPLE
  ./tools/keycloak/apply_smtp.ps1
#>
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
function Read-EnvValue([string]$name, [string]$default = "") {
  $line = Get-Content (Join-Path $root ".env") | Where-Object { $_ -match "^\s*$name\s*=" } | Select-Object -First 1
  if ($line) { $v = (($line -split '=', 2)[1]).Trim(); if ($v) { return $v } }
  return $default
}
$smtp = [ordered]@{
  host = Read-EnvValue "KC_SMTP_HOST" "mailpit"; port = Read-EnvValue "KC_SMTP_PORT" "1025"
  from = Read-EnvValue "KC_SMTP_FROM" "no-reply@vcos.local"; fromDisplayName = "VC-OS"
  auth = Read-EnvValue "KC_SMTP_AUTH" "false"; user = Read-EnvValue "KC_SMTP_USER"
  password = Read-EnvValue "KC_SMTP_PASSWORD"; ssl = Read-EnvValue "KC_SMTP_SSL" "false"
  starttls = Read-EnvValue "KC_SMTP_STARTTLS" "false"
}
if ($smtp.auth -eq "true" -and (-not $smtp.user -or -not $smtp.password)) {
  throw "KC_SMTP_AUTH=true needs KC_SMTP_USER and KC_SMTP_PASSWORD in .env (your mail provider's SMTP credentials)"
}
$json = @{ smtpServer = $smtp } | ConvertTo-Json -Depth 3 -Compress
Push-Location $root
try {
  docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh config credentials --server http://localhost:8080 --realm master --user admin --password admin | Out-Null
  $json | docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh update realms/vc-os -f -
  if ($LASTEXITCODE) { throw "kcadm update failed" }
  # read back from Keycloak (note: 'kcadm get --fields smtpServer' shows {} — read the whole realm instead)
  $now = (docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh get realms/vc-os 2>$null | Out-String | ConvertFrom-Json).smtpServer
  "SMTP settings now in realm vc-os: host=$($now.host) port=$($now.port) from=$($now.from) auth=$($now.auth) " +
    "starttls=$($now.starttls) ssl=$($now.ssl) user=$(if ($now.user) {'(set)'} else {'(none)'})"
} finally { Pop-Location }
