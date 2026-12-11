param([Parameter(Mandatory)][string]$CaseFolder, [ValidateRange(1,24)][int]$Hours = 6)
$ErrorActionPreference = 'Stop'
$folder = (Resolve-Path -LiteralPath $CaseFolder).Path
$python = (Resolve-Path "$PSScriptRoot\..\..\tools\uploader-venv\Scripts\pythonw.exe").Path
$script = (Resolve-Path "$PSScriptRoot\run_rumble.py").Path
if (!(Test-Path -LiteralPath "$folder\rumble-verified.json")) { throw 'Missing Rumble verification receipt' }
$name = 'Bodycam Rumble monitor - ' + (Split-Path $folder -Leaf)
$action = New-ScheduledTaskAction -Execute $python -Argument ('"{0}" monitor "{1}"' -f $script,$folder) -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddHours($Hours) -RepetitionInterval (New-TimeSpan -Hours $Hours)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 12) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($existing -and ($existing.Actions.Execute -ne $python -or $existing.Actions.Arguments -ne $action.Arguments)) { throw 'Another task uses this name' }
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'Read-only Rumble status capture and isolated n8n comparison. Cannot submit videos.' -Force
Get-ScheduledTaskInfo -TaskName $name | Select-Object NextRunTime,LastTaskResult
