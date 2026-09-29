# Master launcher for the Autonomous Job Application Ecosystem.
# Wraps start_all.py so all 7 agent services can be started with one command.
#
# Usage:
#   .\start_all.ps1                    # start every registered app
#   .\start_all.ps1 -Apps dashboard,search
#   .\start_all.ps1 -Mode dev
#   .\start_all.ps1 -List

param(
    [string]$Apps = "all",
    [ValidateSet("dev", "prod")]
    [string]$Mode,
    [switch]$List
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$scriptArgs = @("start_all.py", "--apps", $Apps)
if ($Mode) { $scriptArgs += @("--mode", $Mode) }
if ($List) { $scriptArgs += "--list" }

python @scriptArgs
