# Disposable GitHub-hosted Windows runner only. Never run on a user workstation.
[CmdletBinding()]
param([Parameter(Mandatory)][switch]$DisposableRunner)
$ErrorActionPreference = 'Stop'
if (-not $DisposableRunner -or $env:GITHUB_ACTIONS -ne 'true' -or
    $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows') {
    throw 'Disposable GitHub-hosted Windows runner required'
}
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Administrator required on disposable runner'
}
$python = (Get-Command python.exe -CommandType Application | Select-Object -First 1).Source
$actual = & $python -I -c 'import sys; print(sys.executable)'
if ($LASTEXITCODE -ne 0 -or $actual -ne $python) { throw 'Interpreter identity mismatch' }
$profiles = @(Get-NetFirewallProfile -PolicyStore ActiveStore)
if ($profiles.Count -ne 3 -or @($profiles | Where-Object { $_.Enabled -ne 'True' }).Count) {
    throw 'Active firewall profiles are not all enabled'
}
$work = Join-Path $env:RUNNER_TEMP ("tdk-wfp-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$backup = Join-Path $work 'audit.csv'
$rule = "TDK-WFP-" + [guid]::NewGuid().ToString('N')
$guid = '{0CCE9226-69AE-11D9-BED3-505054503030}'
$backedUp = $false
$ruleCreated = $false
function Invoke-AuditPol([string[]]$Arguments) {
    & "$env:SystemRoot\System32\auditpol.exe" @Arguments | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'auditpol failed' }
}
function Invoke-Worker([string]$Mode) {
    $start = (Get-WinEvent -LogName Security -MaxEvents 1).RecordId
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $python
    $psi.WorkingDirectory = (Get-Location).Path
    $psi.UseShellExecute = $false
    $psi.Environment.Clear()
    foreach ($key in @('SystemRoot','WINDIR','COMSPEC','PATH','PATHEXT')) {
        $value = [Environment]::GetEnvironmentVariable($key)
        if ($value) { $psi.Environment[$key] = $value }
    }
    foreach ($key in @('HOME','USERPROFILE','APPDATA','LOCALAPPDATA','TEMP','TMP')) {
        $psi.Environment[$key] = $work
    }
    $psi.Environment['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'
    $psi.Environment['TDK_DISPOSABLE_WFP_WORKER'] = '1'
    foreach ($arg in @('-B','-m','tools.windows_egress',$Mode)) { $psi.ArgumentList.Add($arg) }
    if ($Mode -eq 'control6') {
        $psi.ArgumentList.Add('--socket-result')
        $psi.ArgumentList.Add((Join-Path $work 'ipv6-socket.txt'))
    }
    if ($Mode -eq 'sdk') {
        $psi.ArgumentList.Add('--cert-dir')
        $psi.ArgumentList.Add((Join-Path $work 'certs'))
    }
    $process = [System.Diagnostics.Process]::Start($psi)
    try {
        $workerPid = $process.Id
        if (-not $process.WaitForExit(120000)) { $process.Kill($true); $process.WaitForExit(); throw 'Worker timeout' }
        if ($process.ExitCode -ne 0) { throw "Synthetic worker failed: $Mode" }
    } finally { $process.Dispose() }
    Start-Sleep -Seconds 3
    $end = (Get-WinEvent -LogName Security -MaxEvents 1).RecordId
    $oldest = (Get-WinEvent -LogName Security -Oldest -MaxEvents 1).RecordId
    if ($end -le $start -or $oldest -gt $start) { throw 'Security log continuity not established' }
    $hex = '0x{0:x}' -f $workerPid
    $query = "*[System[(EventID=5156 or EventID=5157) and EventRecordID > $start and EventRecordID <= $end] and EventData[Data[@Name='ProcessID']='$workerPid' or Data[@Name='ProcessID']='$hex']]"
    $events = @(Get-WinEvent -LogName Security -FilterXPath $query -MaxEvents 10001)
    if (-not $events.Count -or $events.Count -gt 10000) { throw 'Missing or excessive scoped events' }
    $rows = @(foreach ($event in $events) {
        $xml = [xml]$event.ToXml()
        $row = @{ EventID = $event.Id; RecordID = $event.RecordId }
        foreach ($field in @('ProcessID','Application','Direction','SourceAddress','DestAddress','DestPort','Protocol')) {
            $matches = @($xml.Event.EventData.Data | Where-Object { $_.Name -ceq $field })
            if ($matches.Count -ne 1) { throw 'Missing or duplicate event field' }
            $row[$field] = [string]$matches[0].'#text'
        }
        $row
    })
    $out = Join-Path $work "$Mode.json"
    ConvertTo-Json -InputObject $rows -Depth 4 -Compress | Set-Content -LiteralPath $out -Encoding utf8
    @{ Path = $out; Pid = $workerPid }
}
try {
    # Generate only synthetic credentials before starting the PID-scoped WFP worker.
    & $python -B -m tools.synthetic_tls (Join-Path $work 'certs')
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic TLS preparation failed' }
    Invoke-AuditPol @('/backup',"/file:$backup")
    $backedUp = $true
    Invoke-AuditPol @('/set',"/subcategory:$guid",'/success:enable','/failure:enable')
    # Exclude IPv4 127/8 and IPv6 ::1; all other remote addresses are blocked
    # for the selected interpreter. Do not change global firewall profile settings.
    New-NetFirewallRule -Name $rule -DisplayName $rule -Direction Outbound -Action Block -Enabled True -Profile Any -Program $python -RemoteAddress @('0.0.0.0-126.255.255.255','128.0.0.0-255.255.255.255','::','::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff') | Out-Null
    $ruleCreated = $true
    $active = Get-NetFirewallRule -PolicyStore ActiveStore -Name $rule
    if ($active.Enabled -ne 'True' -or $active.Action -ne 'Block' -or $active.Direction -ne 'Outbound' -or
        ($active | Get-NetFirewallApplicationFilter).Program -ne $python) {
        throw 'Scoped active firewall rule not established'
    }
    $control = Invoke-Worker 'control'
    $control6 = Invoke-Worker 'control6'
    $socketResult = Join-Path $work 'ipv6-socket.txt'
    & $python -B -m tools.windows_egress check --control $control.Path --control-pid $control.Pid --control6 $control6.Path --control6-pid $control6.Pid --socket-result $socketResult
    if ($LASTEXITCODE -ne 0) { throw 'WFP controls failed; SDK tests not started' }
    $sdk = Invoke-Worker 'sdk'
    & $python -B -m tools.windows_egress check --control $control.Path --control-pid $control.Pid --control6 $control6.Path --control6-pid $control6.Pid --socket-result $socketResult --sdk $sdk.Path --sdk-pid $sdk.Pid
    if ($LASTEXITCODE -ne 0) { throw 'WFP SDK check failed' }
} finally {
    try {
        if ($ruleCreated) { Remove-NetFirewallRule -Name $rule -ErrorAction Stop }
    } finally {
        try {
            if ($backedUp) { Invoke-AuditPol @('/restore',"/file:$backup") }
        } finally {
            Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction Stop
        }
    }
}
