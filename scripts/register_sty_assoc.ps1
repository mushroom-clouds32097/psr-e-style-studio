# Registers per-user Windows file association AND Open With entries for PSR-E Style Studio.
# No administrator rights required. Run with -Unregister to remove.
param(
    [switch]$Unregister,
    [string]$ExePath = ""
)

$StudioDir = Split-Path -Parent $PSScriptRoot
$IconPath = Join-Path $StudioDir "assets\app_icon.ico"
$ProgId = "PSREStyleStudio.Style"
$Extensions = @(".sty", ".prs", ".pst", ".sst", ".bcs", ".fps")
$Base = "HKCU:\Software\Classes"

if ($Unregister) {
    Remove-Item -Path "$Base\$ProgId" -Recurse -Force -ErrorAction SilentlyContinue
    foreach ($ext in $Extensions) {
        Remove-ItemProperty -Path "$Base\$ext\OpenWithProgids" -Name $ProgId -ErrorAction SilentlyContinue
        if ((Get-ItemProperty -Path "$Base\$ext" -ErrorAction SilentlyContinue).'(default)' -eq $ProgId) {
            Remove-ItemProperty -Path "$Base\$ext" -Name "(default)" -ErrorAction SilentlyContinue
        }
    }
    Write-Host "Removed PSR-E Style Studio file associations."
    exit 0
}

if ($ExePath -and (Test-Path $ExePath)) {
    $Command = "`"$ExePath`" `"%1`""
    $AppIcon = "`"$ExePath`",0"
} else {
    $PythonW = Join-Path $StudioDir ".venv\Scripts\pythonw.exe"
    if (-not (Test-Path $PythonW)) {
        $PythonW = Join-Path (Split-Path -Parent $StudioDir) "Style Creator\.venv\Scripts\pythonw.exe"
    }
    $RunScript = Join-Path $StudioDir "run_studio.py"
    $Command = "`"$PythonW`" `"$RunScript`" `"%1`""
    $AppIcon = "`"$IconPath`""
}

# Register ProgId with Application metadata so Windows 11 Open With shows "PSR-E Style Studio" + icon
New-Item -Path "$Base\$ProgId" -Force | Out-Null
Set-ItemProperty -Path "$Base\$ProgId" -Name "(default)" -Value "Yamaha Keyboard Style"
Set-ItemProperty -Path "$Base\$ProgId" -Name "FriendlyTypeName" -Value "Yamaha Keyboard Style (PSR-E Style Studio)"

New-Item -Path "$Base\$ProgId\Application" -Force | Out-Null
Set-ItemProperty -Path "$Base\$ProgId\Application" -Name "ApplicationName" -Value "PSR-E Style Studio"
Set-ItemProperty -Path "$Base\$ProgId\Application" -Name "ApplicationDescription" -Value "Compose, convert, and preview Yamaha PSR-E SFF1/SFF2 styles"
Set-ItemProperty -Path "$Base\$ProgId\Application" -Name "ApplicationIcon" -Value $AppIcon

New-Item -Path "$Base\$ProgId\DefaultIcon" -Force | Out-Null
Set-ItemProperty -Path "$Base\$ProgId\DefaultIcon" -Name "(default)" -Value $AppIcon

New-Item -Path "$Base\$ProgId\shell\open" -Force | Out-Null
Set-ItemProperty -Path "$Base\$ProgId\shell\open" -Name "(default)" -Value "Preview in PSR-E Style Studio"
Set-ItemProperty -Path "$Base\$ProgId\shell\open" -Name "FriendlyAppName" -Value "PSR-E Style Studio"

New-Item -Path "$Base\$ProgId\shell\open\command" -Force | Out-Null
Set-ItemProperty -Path "$Base\$ProgId\shell\open\command" -Name "(default)" -Value $Command

# Set .sty default AND register ALL Yamaha style extensions in OpenWithProgids
New-Item -Path "$Base\.sty" -Force | Out-Null
Set-ItemProperty -Path "$Base\.sty" -Name "(default)" -Value $ProgId

foreach ($ext in $Extensions) {
    New-Item -Path "$Base\$ext\OpenWithProgids" -Force | Out-Null
    Set-ItemProperty -Path "$Base\$ext\OpenWithProgids" -Name $ProgId -Value "" -Type String
}

# Notify Windows Explorer to refresh file association & Open With caches immediately
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class ShellNotify {
    [DllImport("shell32.dll")]
    public static extern void SHChangeNotify(int wEventId, uint uFlags, IntPtr dwItem1, IntPtr dwItem2);
}
"@
[ShellNotify]::SHChangeNotify(0x08000000, 0x0000, [IntPtr]::Zero, [IntPtr]::Zero)

Write-Host "Registered PSR-E Style Studio in Open With for: $($Extensions -join ', ')"
Write-Host "Command: $Command"
