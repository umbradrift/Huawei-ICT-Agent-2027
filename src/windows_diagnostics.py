"""Bounded Windows probes. Optional network probes use one fixed destination."""
import json
import os
from pathlib import Path
import shutil
import subprocess

from .performance_tuning import read_hardware_sensors
from .system_tools.queries import QUERIES

# Never interpolate chat text, package names, network destinations or paths.
SCRIPTS = {
    **QUERIES,
    "crash": r"""
try {
    $events = Get-WinEvent -FilterHashtable @{LogName='Application'; ProviderName='Application Error';
        Id=1000; StartTime=(Get-Date).AddHours(-24)} -MaxEvents 100 -ErrorAction Stop
} catch {
    if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw }
    $events = @()
}
foreach ($e in $events) {
    $fields = @{}
    foreach ($d in ([xml]$e.ToXml()).Event.EventData.Data) {
        if ($d -is [System.Xml.XmlElement]) {
            $fields[$d.GetAttribute('Name')] = $d.InnerText
        }
    }
    $app = $fields['AppName']
    if (!$app -and $e.Properties.Count -gt 0) { $app = $e.Properties[0].Value }
    [pscustomobject]@{number=[long]$e.RecordId; time=$e.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss');
        app=[IO.Path]::GetFileName([string]$app); module=[IO.Path]::GetFileName([string]$fields['ModuleName']);
        code=[string]$fields['ExceptionCode']}
}
""",
    "network": r"""
Get-NetConnectionProfile | ForEach-Object {
    [pscustomobject]@{v4=$_.IPv4Connectivity.ToString(); v6=$_.IPv6Connectivity.ToString()}
}
""",
    "device": r"""
Get-CimInstance -ClassName Win32_PnPEntity -Filter 'ConfigManagerErrorCode > 0' |
    Where-Object { $_.Present -ne $false } |
    Select-Object -First 50 | ForEach-Object {
        [pscustomobject]@{name=[string]$_.Name; kind=[string]$_.PNPClass;
            code=[int]$_.ConfigManagerErrorCode}
    }
""",
    "recent": r"""
$recent = [Environment]::GetFolderPath('Recent')
if (!$recent) { throw "Recent unavailable" }
$folder = (New-Object -ComObject Shell.Application).Namespace($recent)
$folder.Items() | Select-Object -First 500 | ForEach-Object {
    if ($_.IsLink) {
        $dest = [string]$_.ExtendedProperty('System.Link.TargetParsingPath')
        if ($dest -match '^[A-Za-z]:\\') { [pscustomobject]@{path=$dest} }
    }
}
""",
    "recycle": r"""
$folder = (New-Object -ComObject Shell.Application).Namespace(10)
if (!$folder) { throw "Recycle bin unavailable" }
$folder.Items() | Select-Object -First 2000 | ForEach-Object {
    if (!$_.IsFolder) { [pscustomobject]@{name=[string]$_.Name; path=[string]$_.Path} }
}
""",
    "peripherals": r"""
Get-CimInstance Win32_PnPEntity | Where-Object {
    $_.Present -ne $false -and $_.PNPClass -in @('AudioEndpoint','MEDIA','Camera','Image','Bluetooth',
        'Printer','PrintQueue','Keyboard','Mouse','HIDClass','USB')
} | Select-Object -First 250 | ForEach-Object {
    [pscustomobject]@{name=[string]$_.Name; kind=[string]$_.PNPClass; code=$_.ConfigManagerErrorCode}
}
""",
    "printers": r"""
Get-CimInstance Win32_Printer | Select-Object -First 50 | ForEach-Object {
    [pscustomobject]@{name=[string]$_.Name; offline=[bool]$_.WorkOffline; default=[bool]$_.Default}
}
""",
    "hardware": r"""
$cpu = (Get-CimInstance Win32_Processor | Select-Object -First 1).Name
$ram = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
$gpus = @(Get-CimInstance Win32_VideoController | Select-Object -First 8 | ForEach-Object { [string]$_.Name })
[pscustomobject]@{cpu=[string]$cpu; gpu=$gpus; ram=[long]$ram}
""",
    "apps": r"""
Get-StartApps | Select-Object -First 1500 | ForEach-Object {
    [pscustomobject]@{name=[string]$_.Name; id=[string]$_.AppID}
}
""",
    "echo": r"""
$ping = [System.Net.NetworkInformation.Ping]::new()
try {
    1..3 | ForEach-Object {
        $ms = -1
        try {
            $reply = $ping.Send('www.microsoft.com', 1200)
            if ($reply.Status -eq 'Success') { $ms = [long]$reply.RoundtripTime }
        } catch {}
        [pscustomobject]@{ms=$ms}
    }
} finally { $ping.Dispose() }
""",
    "web": r"""
$dns = $false
try {
    $addresses = Resolve-DnsName -Name 'www.microsoft.com' -DnsOnly -QuickTimeout |
        Where-Object { $_.IPAddress }
    $dns = [bool]$addresses
} catch {}
$status = 0
$response = $null
try {
    $req = [Net.HttpWebRequest]::Create('https://www.microsoft.com/')
    $req.Method = 'HEAD'
    $req.AllowAutoRedirect = $false
    $req.Timeout = 6000
    $req.UseDefaultCredentials = $false
    $response = $req.GetResponse()
} catch {
    $response = $_.Exception.Response
} finally {
    if ($response) {
        $status = [int]$response.StatusCode
        $response.Close()
    }
}
[pscustomobject]@{dns=$dns; status=$status}
""",
}


def powershell(key):
    root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    exe = root / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = ("$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; "
              "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
              "$rows = @(& {\n" + SCRIPTS[key] + "\n}); "
              "ConvertTo-Json -InputObject $rows -Compress -Depth 3")
    proc = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", script],
                          shell=False, stdin=subprocess.DEVNULL, capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW, timeout=18 if key == "web" else 10)
    if proc.returncode:
        raise OSError("Windows 查询失败")
    rows = json.loads(proc.stdout.decode("utf-8-sig"))
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("未知的返回格式")
    return rows


def probe(key):
    if os.name != "nt":
        raise OSError("需要 Windows 桌面")
    if key == "resource":
        import psutil
        cpu = [psutil.cpu_percent(interval=0.5) for _ in range(3)]
        mem = psutil.virtual_memory()
        return {"cpu": round(sum(cpu)/len(cpu)), "memory": round(mem.percent),
                "available": round(mem.available/1024**3, 2)}
    if key == "disk":
        disk = shutil.disk_usage(os.environ.get("SystemRoot", r"C:\Windows"))
        return {"free": round(disk.free/1024**3, 2), "percent": round(100*disk.free/disk.total, 1)}
    if key == "temperature":
        values = [row["Value"] for row in read_hardware_sensors() if row.get("SensorType") == "Temperature"
                  and type(row.get("Value")) in (int, float) and 0 < row["Value"] < 150]
        return round(max(values), 1) if values else None
    if key == "web":
        rows = powershell(key)
        if len(rows) != 1 or type(rows[0].get("dns")) is not bool or type(rows[0].get("status")) is not int:
            raise ValueError("联网检查未返回完整结果")
        return rows[0]
    return powershell(key)
