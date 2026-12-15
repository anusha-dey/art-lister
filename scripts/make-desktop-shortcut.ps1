# Creates an "Art Lister" shortcut on the Windows desktop.
# Run once:  right-click this file > Run with PowerShell
$repo = Split-Path -Parent $PSScriptRoot
$target = Join-Path $repo "Start Art Lister.bat"
$desktop = [Environment]::GetFolderPath("Desktop")   # works when Desktop is redirected into OneDrive too
$lnk = Join-Path $desktop "Art Lister.lnk"

$shell = New-Object -ComObject WScript.Shell
$sc = $shell.CreateShortcut($lnk)
$sc.TargetPath = $target
$sc.WorkingDirectory = $repo
$sc.WindowStyle = 7   # start minimized; the browser opens on its own
$sc.Description = "Open Art Lister"
$sc.IconLocation = "$env:SystemRoot\System32\imageres.dll,67"
$sc.Save()
Write-Host "Shortcut created: $lnk"
