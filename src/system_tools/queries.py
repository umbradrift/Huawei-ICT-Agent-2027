"""Static, local PowerShell probes consumed through windows_diagnostics.powershell."""

QUERIES = {
    "boot_events": r"""
try {
    $items = Get-WinEvent -FilterHashtable @{
        LogName='Microsoft-Windows-Diagnostics-Performance/Operational'; Id=100,101
    } -MaxEvents 60
} catch {
    if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw }
    $items = @()
}
foreach ($e in $items) {
    $f = @{}
    foreach ($d in ([xml]$e.ToXml()).Event.EventData.Data) {
        if ($d -is [System.Xml.XmlElement]) { $f[$d.GetAttribute('Name')] = $d.InnerText }
    }
    if ($e.Id -eq 100) {
        [pscustomobject]@{event=100; stamp=$e.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss');
            ms=[long]$f['BootTime']; main=[long]$f['MainPathBootTime']; post=[long]$f['BootPostBootTime']}
    } else {
        [pscustomobject]@{event=101; stamp=$e.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss');
            app=[IO.Path]::GetFileName([string]$f['Name']); ms=[long]$f['TotalTime']}
    }
}
""",
    "battery_cells": r"""
$static = @(Get-CimInstance -Namespace root/WMI -ClassName BatteryStaticData)
$full = @(Get-CimInstance -Namespace root/WMI -ClassName BatteryFullChargedCapacity)
$state = @(Get-CimInstance -Namespace root/WMI -ClassName BatteryStatus -ErrorAction SilentlyContinue)
foreach ($cell in $static) {
    $cap = $full | Where-Object { $_.InstanceName -eq $cell.InstanceName } | Select-Object -First 1
    $now = $state | Where-Object { $_.InstanceName -eq $cell.InstanceName } | Select-Object -First 1
    [pscustomobject]@{design=$cell.DesignedCapacity; full=$cap.FullChargedCapacity;
        relative=($null -eq $cell.Capabilities -or ($cell.Capabilities -band 1073741824) -ne 0);
        remaining=$now.RemainingCapacity; draining=$now.Discharging; rate=$now.DischargeRate}
}
""",
    "driver_list": r"""
Get-CimInstance -ClassName Win32_PnPSignedDriver | Select-Object -First 1501 |
    ForEach-Object {
        [pscustomobject]@{id=[string]$_.DeviceID; name=[string]$_.DeviceName;
            vendor=[string]$_.DriverProviderName; version=[string]$_.DriverVersion;
            signed=$_.IsSigned; inf=[string]$_.InfName; kind=[string]$_.DeviceClass;
            date=$(if ($_.DriverDate) { $_.DriverDate.ToString('yyyy-MM-dd') } else { '' })}
    }
""",
    "update_history": r"""
$session = New-Object -ComObject Microsoft.Update.Session
$searcher = $session.CreateUpdateSearcher()
$searcher.Online = $false
$count = [Math]::Min($searcher.GetTotalHistoryCount(),100)
if ($count -gt 0) {
    $history = $searcher.QueryHistory(0,$count)
    $history | ForEach-Object {
        [pscustomobject]@{id=[string]$_.UpdateIdentity.UpdateID; title=[string]$_.Title;
            stamp=$_.Date.ToString('yyyy-MM-dd HH:mm:ss'); action=[int]$_.Operation;
            status=[int]$_.ResultCode; code=[long]$_.HResult}
    }
}
""",
    "volumes": r"""
Get-CimInstance -ClassName Win32_LogicalDisk -Filter 'DriveType=2 OR DriveType=3' |
    ForEach-Object {
        [pscustomobject]@{drive=$_.DeviceID; removable=($_.DriveType -eq 2);
            system=$_.FileSystem; size=$_.Size; free=$_.FreeSpace}
    }
""",
    "physical": r"""
Get-PhysicalDisk | Select-Object -First 64 | ForEach-Object {
    $disk = $_
    $sample = $null
    try { $sample = $disk | Get-StorageReliabilityCounter -ErrorAction Stop } catch {}
    [pscustomobject]@{number=[string]$disk.DeviceId; name=[string]$disk.FriendlyName;
        bus=$disk.BusType.ToString(); kind=$disk.MediaType.ToString(); size=$disk.Size;
        status=$disk.HealthStatus.ToString(); operational=($disk.OperationalStatus -join ',');
        wear=$sample.Wear; temperature=$sample.Temperature; hours=$sample.PowerOnHours;
        readErrors=$sample.ReadErrorsUncorrected; writeErrors=$sample.WriteErrorsUncorrected}
}
""",
    "os_build": r"""
$os = Get-CimInstance -ClassName Win32_OperatingSystem
$ubr = (Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').UBR
[pscustomobject]@{name=$os.Caption; version=$os.Version; revision=$ubr; arch=$os.OSArchitecture}
""",
}
