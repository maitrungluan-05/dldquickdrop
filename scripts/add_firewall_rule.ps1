param(
    [int]$Port = 8765
)
$ErrorActionPreference = "Stop"

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Warning "Please run this script in an Elevated (Run as Administrator) PowerShell terminal."
    exit 1
}

$RuleName = "DLD QuickDrop LAN Receiver (TCP $Port)"
Remove-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue
New-NetFirewallRule `
    -DisplayName $RuleName `
    -Direction Inbound `
    -Protocol TCP `
    -LocalPort $Port `
    -Action Allow `
    -Profile Private | Out-Null

Write-Host "Firewall rule '$RuleName' created for Private network profile only." -ForegroundColor Green
