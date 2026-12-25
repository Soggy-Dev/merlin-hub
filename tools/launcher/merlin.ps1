# Starts everything M.E.R.L.I.N. needs and opens the hall in a window of its own, or stops it all again with -Stop.
# Run by the desktop shortcuts that install.ps1 makes. Nothing here is reachable from outside this computer.
# -Again: the hall's page has crashed (briefing/hall_window.py): what is left of its window is shut, and it is opened as always.
param([switch]$Stop, [switch]$NoWindow, [switch]$Again)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Front = Join-Path $Root 'frontend'
$Data = Join-Path $env:LOCALAPPDATA 'MERLIN'
$Profile_ = Join-Path $Data 'edge'
$BootFile = Join-Path $Data 'boot.json'
$Log = Join-Path $Data 'launcher.log'
$HallPort = 3100; $EyePort = 4173; $HubPort = 8000; $BriefPort = 8787; $RouterPort = 8790
$Hall = "http://localhost:$HallPort/hall"
New-Item -ItemType Directory -Force $Data | Out-Null
Add-Type -AssemblyName System.Windows.Forms
Add-Type -Namespace Win -Name Api -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h); [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c); [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);'

function Write-Log($text) { try { Add-Content -Path $Log -Value ("{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $text) -Encoding utf8 } catch {} }
function Set-Boot($step, $problem) {
    $json = @{ step = $step; error = $problem } | ConvertTo-Json -Compress
    [IO.File]::WriteAllText("$BootFile.new", $json, (New-Object Text.UTF8Encoding $false)); Move-Item -Force "$BootFile.new" $BootFile
    [IO.File]::WriteAllText((Join-Path $Data 'boot.js'), "window.MERLIN=$json", (New-Object Text.UTF8Encoding $false))
    if ($problem) { Write-Log "PROBLEM: $problem" } else { Write-Log $step }
}
function Show-Problem($text) { Write-Log "PROBLEM: $text"; [void][System.Windows.Forms.MessageBox]::Show("$text`n`nDetails: $Log", 'M.E.R.L.I.N.', 'OK', 'Error') }
function Get-Setting($name) {
    $v = [Environment]::GetEnvironmentVariable($name); if ($v) { return $v }
    foreach ($file in '.env', '.env.agents') { $file = Join-Path $Root $file
        if (Test-Path $file) { foreach ($line in [IO.File]::ReadAllLines($file)) { if ($line -match "^\s*$name\s*=\s*(.*?)\s*$") { return $Matches[1].Trim('"', "'") } } } }
    return ''
}
# Addresses are given as 127.0.0.1: "localhost" is tried over IPv6 first, which costs two seconds each time.
function Test-Url($url, $seconds = 2) { try { $r = [Net.WebRequest]::Create($url); $r.Timeout = $seconds * 1000; $r.Proxy = $null; $a = $r.GetResponse(); $ok = [int]$a.StatusCode -lt 400; $a.Close(); return $ok } catch { return $false } }
function Test-Port($port) { [bool]([Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() | Where-Object { $_.Port -eq $port }) }
# The process listening on a port of this computer, with its command line.
function Get-Listener($port) {
    if (-not (Test-Port $port)) { return }
    foreach ($line in (& "$env:SystemRoot\System32\netstat.exe" -ano)) { if ($line -match "^\s*TCP\s+\S+:$port\s+\S+:0\s+\S+\s+(\d+)\s*$") { return Get-CimInstance Win32_Process -Filter "ProcessId=$($Matches[1])" } }
}
function Get-Edge($dir) { Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($dir) } }
function Get-EdgeWindow($dir) { Get-Edge $dir | Where-Object { $_.CommandLine -notmatch '--type=' } | ForEach-Object { Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue } | Where-Object { $_.MainWindowHandle -ne [IntPtr]::Zero } | Select-Object -First 1 }
function Close-Edge($dir) {
    $w = Get-EdgeWindow $dir; if ($w) { [void]$w.CloseMainWindow(); [void]$w.WaitForExit(4000) }
    Get-Edge $dir | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}
function Start-Quiet($exe, $arguments, $dir, $name) {
    Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $dir -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $Data "$name.log") -RedirectStandardError (Join-Path $Data "$name.err.log")
}
# Runs a program to its end without a window. Returns its exit code; what it said goes to a log file.
function Invoke-Quiet($exe, $arguments, $dir, $name, $seconds) {
    $p = Start-Quiet $exe $arguments $dir $name; [void]$p.Handle
    if (-not $p.WaitForExit($seconds * 1000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; return -1 }
    return $p.ExitCode
}
function Test-Ours($process, $dir, $what) { $process -and $process.CommandLine -and $process.CommandLine.Contains($what) -and ($process.CommandLine.Contains($dir) -or $process.CommandLine.Contains($dir.Replace('\', '/'))) }
function Get-EyeDir { $d = Get-Setting 'MERLIN_GODS_EYE_DIR'; if (-not $d) { $d = Join-Path (Split-Path $Root) 'gods-eye-view' }; if (Test-Path (Join-Path $d 'vite.merlin.config.js')) { return (Resolve-Path $d).Path } }

# ---------------------------------------------------------------- stop
if ($Stop) {
    Write-Log 'Stopping'
    Close-Edge $Profile_
    $h = Get-Listener $HallPort; if (Test-Ours $h $Front 'next') { Stop-Process -Id $h.ProcessId -Force }
    $eye = Get-EyeDir; if ($eye) { $e = Get-Listener $EyePort; if (Test-Ours $e $eye 'vite') { Stop-Process -Id $e.ProcessId -Force } }
    $b = Get-Listener $BriefPort; if (Test-Ours $b $Root 'briefing') { Stop-Process -Id $b.ProcessId -Force }
    $r = Get-Listener $RouterPort; if (Test-Ours $r $Root 'router') { Stop-Process -Id $r.ProcessId -Force }
    $q = Get-Listener 8080; if ($q -and $q.CommandLine -and $q.CommandLine.Contains('llama-server') -and $q.CommandLine.Contains('--sleep-idle-seconds')) { Stop-Process -Id $q.ProcessId -Force } # Qwen's server, started by the router
    # The language model stays loaded for half an hour after its last use, so it is sent away here.
    try { foreach ($m in (Invoke-RestMethod 'http://127.0.0.1:11434/api/ps' -TimeoutSec 3).models) { if ($m.name -like 'gemma4:*' -or $m.name -like 'nemotron*') { [void](Invoke-RestMethod 'http://127.0.0.1:11434/api/generate' -Method Post -ContentType 'application/json' -Body (@{ model = $m.name; keep_alive = 0 } | ConvertTo-Json) -TimeoutSec 10) } } } catch { }
    $said = 'M.E.R.L.I.N. has stopped. Your entries are kept.'
    $docker = Get-Command docker -ErrorAction SilentlyContinue
    if ($docker -and (Invoke-Quiet $docker.Source 'info' $Root 'docker-info' 15) -eq 0) {
        if ((Invoke-Quiet $docker.Source 'compose --profile tunnel stop' $Root 'compose-stop' 90) -ne 0) { $said = "The hall has stopped, but its containers did not answer. See $Data\compose-stop.err.log" }
    }
    Set-Boot '' $null; Write-Log $said
    if (-not $NoWindow) { [void](New-Object -ComObject WScript.Shell).Popup($said, 4, 'M.E.R.L.I.N.', 64) }
    exit
}

# ---------------------------------------------------------------- start
$created = $false
$mutex = New-Object Threading.Mutex($true, 'Local\MERLIN-launcher', [ref]$created)
$open = if (-not $Again) { Get-EdgeWindow $Profile_ }
if ($open) { if ([Win.Api]::IsIconic($open.MainWindowHandle)) { [void][Win.Api]::ShowWindow($open.MainWindowHandle, 9) }; [void][Win.Api]::SetForegroundWindow($open.MainWindowHandle) }
if (-not $created) { exit } # a double click while it is already starting
if ($Again) { Write-Log 'The hall crashed, so it is opened again'; Close-Edge $Profile_ }
if ((Test-Path $Log) -and (Get-Item $Log).Length -gt 500kb) { Remove-Item $Log -Confirm:$false }

$Edge = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe' -ErrorAction SilentlyContinue).'(default)'
function Open-Window($url, $dir) {
    if ($NoWindow) { return }
    # Edge ignores what a page asks for, so the graphics chip is chosen here: the fast one on mains power, the frugal one on battery.
    $mains = [System.Windows.Forms.SystemInformation]::PowerStatus.PowerLineStatus -ne 'Offline'
    $gpu = if ($mains) { '--force_high_performance_gpu' } else { '--force_low_power_gpu' }
    Write-Log "Opening the window ($gpu)"
    Start-Process -FilePath $Edge -ArgumentList "--app=$url", "--user-data-dir=`"$dir`"", $gpu, '--start-maximized', '--no-first-run', '--no-default-browser-check', '--disable-sync', '--disable-features=msEdgeSidebarV2,Translate', '--autoplay-policy=no-user-gesture-required'
}

try {
    if (-not $Edge) { Show-Problem 'Microsoft Edge was not found. The hall opens in an Edge window.'; exit 1 }
    $node = Get-Command node -ErrorAction SilentlyContinue
    $node = if ($node) { $node.Source } else { Join-Path $env:ProgramFiles 'nodejs\node.exe' }
    if (-not (Test-Path $node)) { Show-Problem 'Node.js was not found. Install it from nodejs.org, then try again.'; exit 1 }
    Set-Boot 'Opening the hall' $null

    # The hall. If it already runs, it is used as it is.
    $running = Get-Listener $HallPort
    if ($running -and -not (Test-Url "http://127.0.0.1:$HallPort/hall/boot" 5)) { Show-Problem "Port $HallPort is used by another program ($($running.Name)), so the hall cannot start. Close it, then try again."; exit 1 }
    if (-not $running) {
        $env:MERLIN_DIST_DIR = '.next-hall'; $env:MERLIN_BOOT_FILE = $BootFile; $env:NEXT_TELEMETRY_DISABLED = '1'; $light = Get-Setting 'MERLIN_LIGHT_AT'; if ($light) { $env:MERLIN_LIGHT_AT = $light }
        $env:MERLIN_MCP_HOST = Get-Setting 'MERLIN_MCP_HOST' # the public address, so that the hall can warn when it is out of reach
        $built = Join-Path $Front '.next-hall\BUILD_ID'
        $sources = @('app', 'components', 'package.json', 'next.config.mjs', 'tsconfig.json') | ForEach-Object { Join-Path $Front $_ } | Where-Object { Test-Path $_ } | ForEach-Object { if (Test-Path $_ -PathType Container) { Get-ChildItem $_ -Recurse -File } else { Get-Item $_ } }
        $newest = ($sources | Measure-Object LastWriteTimeUtc -Maximum).Maximum
        if (-not (Test-Path $built) -or (Get-Item $built).LastWriteTimeUtc -lt $newest) {
            $first = Join-Path $Data 'edge-first'
            Set-Boot 'Preparing the hall. This happens once after an update and takes about a minute.' $null
            Open-Window (([Uri](Join-Path $PSScriptRoot 'first.html')).AbsoluteUri + '?boot=' + [Uri]::EscapeDataString(([Uri](Join-Path $Data 'boot.js')).AbsoluteUri)) $first
            $npm = Join-Path (Split-Path $node) 'npm.cmd'
            if (-not (Test-Path (Join-Path $Front 'node_modules\next')) -and (Invoke-Quiet $npm 'install --no-audit --no-fund' $Front 'npm' 600) -ne 0) { Close-Edge $first; Show-Problem "The hall's packages could not be installed. See $Data\npm.err.log"; exit 1 }
            $code = Invoke-Quiet $node 'node_modules\next\dist\bin\next build' $Front 'build' 600
            if ($code -ne 0) { Close-Edge $first; Show-Problem "The hall could not be built. See $Data\build.log and build.err.log"; exit 1 }
        }
        [void](Start-Quiet $node "`"$(Join-Path $Front 'node_modules\next\dist\bin\next')`" start -H 127.0.0.1 -p $HallPort" $Front 'hall')
        $until = (Get-Date).AddSeconds(40)
        while (-not (Test-Port $HallPort) -or -not (Test-Url "http://127.0.0.1:$HallPort/hall/boot")) { if ((Get-Date) -gt $until) { Show-Problem "The hall did not start. See $Data\hall.err.log"; exit 1 }; Start-Sleep -Milliseconds 150 }
        if ($first) { Close-Edge $first }
    }
    if (-not $open) { Open-Window $Hall $Profile_ }

    # Everything below goes on while the opening plays. The hall shows the steps, and anything that goes wrong.
    $eye = Get-EyeDir
    if ($eye -and -not (Test-Port $EyePort)) {
        if (Test-Path (Join-Path $eye 'node_modules\vite\bin\vite.js')) { [void](Start-Quiet $node "`"$(Join-Path $eye 'node_modules\vite\bin\vite.js')`" --config vite.merlin.config.js" $eye 'gods-eye'); Write-Log "Started God's Eye View" }
        else { Write-Log "God's Eye View is not installed (no node_modules); its node will say so" }
    }
    $cad = Join-Path $Root 'local\cadenv\Scripts\python.exe'
    if (Test-Path $cad) { [void](Start-Quiet $cad "`"$(Join-Path $Root 'tools\drone\update.py')`"" $Root 'drone') }

    # The router: checks what leaves this computer, keeps the ledger, and gives the graphics card to games. Without it nothing goes to Gemini.
    if (-not (Test-Port $RouterPort)) {
        $py = Join-Path $Root 'local\briefenv\Scripts\python.exe'; if (-not (Test-Path $py)) { $py = (Get-Command python -ErrorAction SilentlyContinue).Source }
        if ($py) { [void](Start-Quiet $py "`"$(Join-Path $Root 'router\start.py')`" serve" $Root 'router'); Write-Log 'Started the router' } else { Write-Log 'Python was not found, so there is no router and nothing is sent to Gemini' }
    }
    # The briefing: reads its sources and answers questions. Without Python the hall simply has no brief. It starts before the hub, because it loads his voice, ears and model meanwhile.
    if (-not (Test-Port $BriefPort)) {
        $py = Join-Path $Root 'local\briefenv\Scripts\python.exe'; if (-not (Test-Path $py)) { $py = (Get-Command python -ErrorAction SilentlyContinue).Source }
        if ($py) { [void](Start-Quiet $py "`"$(Join-Path $Root 'briefing\start.py')`"" $Root 'briefing'); Write-Log 'Started the briefing' } else { Write-Log 'Python was not found, so there is no briefing' }
    }

    if (-not (Test-Port $HubPort) -or -not (Test-Url "http://127.0.0.1:$HubPort/api/health" 3)) {
        $docker = Get-Command docker -ErrorAction SilentlyContinue
        if (-not $docker) { Set-Boot 'Starting the hub' 'Docker Desktop was not found. Install it, then start M.E.R.L.I.N. again.'; exit 1 }
        if (-not (Test-Path (Join-Path $Root '.env'))) { Set-Boot 'Starting the hub' 'There is no .env file yet. Copy .env.example to .env and fill it in, as the README explains.'; exit 1 }
        if ((Invoke-Quiet $docker.Source 'info' $Root 'docker-info' 20) -ne 0) {
            Set-Boot 'Starting Docker' $null
            [void](Invoke-Quiet $docker.Source 'desktop start --detach' $Root 'docker-start' 60)
            $until = (Get-Date).AddSeconds(240)
            while ((Invoke-Quiet $docker.Source 'info' $Root 'docker-info' 20) -ne 0) { if ((Get-Date) -gt $until) { Set-Boot 'Starting Docker' 'Docker Desktop did not start within four minutes. Open it to see why, then start M.E.R.L.I.N. again.'; exit 1 }; Start-Sleep -Milliseconds 700 }
        }
        Set-Boot 'Starting the hub' $null
        if ((Invoke-Quiet $docker.Source 'compose up -d postgres backend' $Root 'compose' 600) -ne 0) {
            $why = (Get-Content (Join-Path $Data 'compose.err.log') -Tail 1 -ErrorAction SilentlyContinue)
            Set-Boot 'Starting the hub' "Docker could not start the hub: $why"; exit 1
        }
        $until = (Get-Date).AddSeconds(120)
        while (-not (Test-Url "http://127.0.0.1:$HubPort/api/health" 3)) { if ((Get-Date) -gt $until) { Set-Boot 'Starting the hub' 'The hub started but does not answer. Look at "docker compose logs backend".'; exit 1 }; Start-Sleep -Milliseconds 500 }
    }
    # The rest of what Stop shuts down, in the order in which one needs the other: the dashboard, the gateway, the tunnel. The hall
    # opens without them, so a failure stops nothing here; the hall itself warns when the public address can't be reached.
    $docker = Get-Command docker -ErrorAction SilentlyContinue
    if ($docker) {
        $rest = @('frontend'); if (Get-Setting 'CLOUDFLARE_TUNNEL_TOKEN') { $rest += 'mcp-gateway', 'tunnel' }
        [void](Invoke-Quiet $docker.Source 'compose --profile tunnel ps --services --status running' $Root 'compose-ps' 30)
        $up = @(Get-Content (Join-Path $Data 'compose-ps.log') -ErrorAction SilentlyContinue | ForEach-Object { $_.Trim() })
        foreach ($part in $rest) {
            if ($up -contains $part) { Write-Log "Already running: $part"; continue }
            Set-Boot $(if ($part -eq 'frontend') { 'Starting the dashboard' } else { 'Starting the connector' }) $null
            if ((Invoke-Quiet $docker.Source "compose --profile tunnel up -d --no-deps $part" $Root "compose-$part" 300) -eq 0) { Write-Log "Started: $part" } else { Write-Log "Could not start $part. See $Data\compose-$part.err.log" }
        }
    }
    # Merlin loads his ears, his voice and his language model while the rest starts. "Ready" waits for that, but never longer than a minute and a half.
    $until = (Get-Date).AddSeconds(90)
    while (Test-Port $BriefPort) {
        $warm = $null; try { $warm = (Invoke-RestMethod "http://127.0.0.1:$BriefPort/health" -TimeoutSec 3).warm } catch { }
        if ($warm -and $warm.ready) { Write-Log "Merlin is ready. $($warm.why)"; break }
        if ((Get-Date) -gt $until) { Write-Log 'Merlin was not ready after 90 seconds. See briefing.log'; break }
        Set-Boot 'Warming Merlin up' $null; Start-Sleep -Milliseconds 700
    }
    Set-Boot 'Ready' $null
} catch { Set-Boot 'Starting' "$($_.Exception.Message)"; Show-Problem "Something unexpected went wrong: $($_.Exception.Message)"; exit 1 }
finally { $mutex.ReleaseMutex(); $mutex.Dispose() }
