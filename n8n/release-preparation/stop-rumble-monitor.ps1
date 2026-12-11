[CmdletBinding(SupportsShouldProcess)]
param([Parameter(Mandatory)][string]$CaseFolder)
$ErrorActionPreference = 'Stop'
$folder = (Resolve-Path -LiteralPath $CaseFolder).Path
$name = 'Bodycam Rumble monitor - ' + (Split-Path $folder -Leaf)
$python = (Resolve-Path "$PSScriptRoot\..\..\tools\uploader-venv\Scripts\pythonw.exe").Path
$expected = '"{0}\run_rumble.py" monitor "{1}"' -f $PSScriptRoot,$folder
$task = Get-ScheduledTask -TaskPath '\' -TaskName $name
if (@($task).Count -ne 1 -or $task.TaskName -ne $name -or $task.Actions.Count -ne 1 -or
    $task.Actions.Execute -ne $python -or $task.Actions.Arguments -ne $expected) {
    throw 'Task identity mismatch. Monitor left unchanged.'
}
if ($PSCmdlet.ShouldProcess($name, 'Disable completed monitor')) {
    $task | Disable-ScheduledTask | Out-Null
    if ((Get-ScheduledTask -TaskPath '\' -TaskName $name).Settings.Enabled) {
        throw 'Could not confirm that the monitor stopped'
    }
}
