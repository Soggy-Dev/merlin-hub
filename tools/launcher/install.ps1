# Puts two icons on the desktop: M.E.R.L.I.N., and one that stops it.   powershell -ExecutionPolicy Bypass -File tools\launcher\install.ps1
$ErrorActionPreference = 'Stop'
$desktop = [Environment]::GetFolderPath('Desktop'); $shell = New-Object -ComObject WScript.Shell; $script = Join-Path $PSScriptRoot 'merlin.ps1'
foreach ($s in @(@('M.E.R.L.I.N', '', 'merlin.ico', 'Start M.E.R.L.I.N. and open the hall'), @('Stop M.E.R.L.I.N', ' -Stop', 'merlin-stop.ico', 'Stop M.E.R.L.I.N.; entries are kept'))) {
    $l = $shell.CreateShortcut((Join-Path $desktop "$($s[0]).lnk"))
    $l.TargetPath = Join-Path $env:SystemRoot 'System32\conhost.exe' # with --headless there is never a console window, not even for a moment
    $l.Arguments = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$script`"$($s[1])"
    $l.WorkingDirectory = $PSScriptRoot; $l.IconLocation = (Join-Path $PSScriptRoot $s[2]) + ',0'; $l.Description = $s[3]; $l.Save()
}
"Two icons are on your desktop: M.E.R.L.I.N and Stop M.E.R.L.I.N."
