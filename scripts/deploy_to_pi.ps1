param(
    [string]$PiHost = "rat-monitor.local",
    [string]$PiUser = "yanglab",
    [string]$RemoteDir = "/home/yanglab/Mlx90640Data/RAT-MONITOR-PROJECT-MASTER"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

ssh "$PiUser@$PiHost" "mkdir -p '$RemoteDir'"
scp -r `
    "$Root/README.md" `
    "$Root/requirements.txt" `
    "$Root/src" `
    "$Root/config" `
    "$Root/scripts" `
    "$Root/Plan" `
    "${PiUser}@${PiHost}:$RemoteDir"

Write-Host "Deployed to ${PiUser}@${PiHost}:$RemoteDir"

