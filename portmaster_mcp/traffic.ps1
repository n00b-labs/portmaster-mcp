# Bytes per program as Windows itself counted them. Needs Windows PowerShell 5.1 (WinRT), no administrator rights.
param([long]$From, [long]$To)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Networking.Connectivity.NetworkInformation, Windows.Networking.Connectivity, ContentType = WindowsRuntime]
$null = [Windows.Networking.Connectivity.NetworkUsageStates, Windows.Networking.Connectivity, ContentType = WindowsRuntime]
$null = [Windows.Networking.Connectivity.AttributedNetworkUsage, Windows.Networking.Connectivity, ContentType = WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
$type = [System.Collections.Generic.IReadOnlyList[Windows.Networking.Connectivity.AttributedNetworkUsage]]
$states = New-Object Windows.Networking.Connectivity.NetworkUsageStates
$start = [DateTimeOffset]::FromUnixTimeSeconds($From)
$end = [DateTimeOffset]::FromUnixTimeSeconds($To)
$rows = foreach ($profile in [Windows.Networking.Connectivity.NetworkInformation]::GetConnectionProfiles()) {
    try { $usage = $profile.GetAttributedNetworkUsageAsync($start, $end, $states) }
    catch {
        if ($_.Exception.GetBaseException() -is [NotImplementedException]) { exit 3 }  # Windows Server
        throw
    }
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($usage))
    if (-not $task.Wait(20000)) { throw 'Windows did not answer in 20 seconds' }
    foreach ($x in $task.Result) {
        if ($x.BytesSent -or $x.BytesReceived) {
            [pscustomobject]@{ id = "$($x.AttributionId)"; name = "$($x.AttributionName)"; sent = $x.BytesSent; received = $x.BytesReceived }
        }
    }
}
ConvertTo-Json -Compress -InputObject @($rows)
