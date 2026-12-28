# Installs Mateen as an instructor would, brings the real model with the button, updates, and removes it. Uses the internet.
param([string]$Setup, [string]$Next, [string]$Results)
$ErrorActionPreference = "Stop"
if (Test-Path "$env:LOCALAPPDATA\Mateen") { throw "Mateen was used on this computer: this test would delete its settings" }
New-Item -ItemType Directory -Force $Results | Out-Null
$app = "$env:LOCALAPPDATA\Programs\Mateen"
$model = "$env:LOCALAPPDATA\Mateen\model\Qwen3.5-4B-Q4_K_M.gguf"
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E0B3B52-0C0B-4C0E-9A55-6D1B6C8E3F27}_is1"
$icon = -join [char[]](0x0645, 0x062A, 0x064A, 0x0646)
$menu = "$([Environment]::GetFolderPath('Programs'))\$icon.lnk"
$desktop = "$([Environment]::GetFolderPath('Desktop'))\$icon.lnk"

function Invoke-Setup([string]$name) {
    $run = Start-Process $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LANG=ar", "/LOG=`"$Results\$name.log`"" -PassThru -Wait
    $run.ExitCode
}
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -Namespace Win -Name Api -MemberDefinition @"
[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr window, int how);
[DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr window, int x, int y, int width, int height, bool draw);
"@
function Save-Screen([string]$name) {
    $size = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $image = New-Object System.Drawing.Bitmap $size.Width, $size.Height
    [System.Drawing.Graphics]::FromImage($image).CopyFromScreen(0, 0, 0, 0, $image.Size)
    $image.Save("$Results\$name.png")
}
function Wait-Window {
    $end = (Get-Date).AddSeconds(60)
    while (-not ($shown = Get-Process Mateen -ErrorAction SilentlyContinue | Where-Object MainWindowHandle -ne 0)) {
        if ((Get-Date) -gt $end) { throw "Mateen did not show its window" }; Start-Sleep 1
    }
    $shown
}
function Invoke-Get([string]$name) {
    $folder = Join-Path $env:RUNNER_TEMP $name
    New-Item -ItemType Directory -Force $folder | Out-Null
    $run = Start-Process "$app\Mateen.exe" -ArgumentList "--self-test", "`"$folder`"", "--get" -PassThru
    if (-not $run.WaitForExit(1000000)) { $run.Kill(); throw "${name}: Mateen did not close" }
    Copy-Item "$folder\result.json" "$Results\$name.json"
    $result = Get-Content "$Results\$name.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $result.ok) { throw "${name}: $($result.error) $($result.status.getting.trouble)" }
    $result
}

# 1. What the instructor sees first.
$wizard = Start-Process $Setup -ArgumentList "/LANG=ar" -PassThru
Start-Sleep 6
Save-Screen "setup"
Get-CimInstance Win32_Process -Filter "ParentProcessId=$($wizard.Id)" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Stop-Process -Id $wizard.Id -Force -ErrorAction SilentlyContinue
Start-Sleep 2

# 2. Installed for this user only.
if ($code = Invoke-Setup "install") { throw "the installer ended with $code" }
foreach ($path in "$app\Mateen.exe", "$app\LICENSE.txt", $key, $menu, $desktop) { if (-not (Test-Path $path)) { throw "missing: $path" } }

# Its icon on the desktop opens it. The pictures are for a person to look at.
(New-Object -ComObject Shell.Application).MinimizeAll()
Start-Sleep 3
Save-Screen "desktop"
Start-Process $desktop
$shown = Wait-Window
Start-Sleep 8
Save-Screen "opened"
[Win.Api]::ShowWindow($shown.MainWindowHandle, 9) | Out-Null  # as a window, not the whole screen
[Win.Api]::MoveWindow($shown.MainWindowHandle, 110, 40, 890, 640, $true) | Out-Null
Start-Sleep 3
Save-Screen "window"
Get-Process Mateen | Stop-Process -Force
Start-Sleep 3
# The model began to come by itself. The next step starts without it.
$came = Get-ChildItem "$model*" -ErrorAction SilentlyContinue | Measure-Object Length -Sum
if (-not $came.Sum) { throw "the model did not begin to come by itself" }
Write-Host "came by itself: $($came.Sum) bytes"
Remove-Item "$env:LOCALAPPDATA\Mateen" -Recurse -Force

# 3. The button brings the real model, with a stop on the way, and the model starts.
$got = Invoke-Get "get"
Write-Host "model: $((Get-Item $model).Length) bytes in $($got.seconds) seconds, went on after $($got.kept)"
if ($got.kept -lt 50000000) { throw "the stop lost what had come" }

# 4. An update while Mateen is open is refused; then it goes through, old parts go, the model stays.
$folder = Join-Path $env:RUNNER_TEMP "open"
New-Item -ItemType Directory -Force $folder | Out-Null
$open = Start-Process "$app\Mateen.exe" -PassThru
Wait-Window | Out-Null
$code = Invoke-Setup "while-open"
if ($open.HasExited) { throw "Mateen did not stay open, so this proves nothing" }
Stop-Process -Id $open.Id -Force
if ($code -eq 0) { throw "the installer replaced Mateen while it was open" }
Start-Sleep 3
Set-Content "$app\_internal\old.txt" "from an earlier version"
if ($code = Invoke-Setup "update") { throw "the update ended with $code" }
if (Test-Path "$app\_internal\old.txt") { throw "a part of the earlier version stayed" }
$again = Invoke-Get "after-update"
if ($again.model_at_first -ne (Split-Path $model -Leaf)) { throw "the model was forgotten after the update" }

# 5. Mateen updates itself: it asks, tells, fetches, closes, and the installer opens the new one.
$folder = Join-Path $env:RUNNER_TEMP "update"
New-Item -ItemType Directory -Force $folder | Out-Null
$site = Start-Process uv -ArgumentList "run", "--no-sync", "python", "packaging/update-test.py", $Next, "`"$folder`"" -PassThru -NoNewWindow
$end = (Get-Date).AddSeconds(40)
while (-not (Test-Path "$folder\update-test.json")) { if ((Get-Date) -gt $end) { throw "the test's release was not served" }; Start-Sleep 1 }
Start-Sleep 1
$before = Start-Process "$app\Mateen.exe" -ArgumentList "--self-test", "`"$folder`"", "--update" -PassThru
if (-not $before.WaitForExit(300000)) { throw "Mateen did not close for its update" }
Copy-Item "$folder\result.json" "$Results\update.json"
$told = Get-Content "$Results\update.json" -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not $told.ok) { throw "update: $($told.error) $($told.trouble)" }
$end = (Get-Date).AddSeconds(180)
while (-not ($after = Get-Process Mateen -ErrorAction SilentlyContinue)) { if ((Get-Date) -gt $end) { throw "the new Mateen did not open" }; Start-Sleep 1 }
Wait-Window | Out-Null
Start-Sleep 3
$number = (Get-ItemProperty $key).DisplayVersion
Write-Host "updated itself to $number"
if ($number -ne "9.9.9") { throw "still version $number" }
$after = @(Get-Process Mateen -ErrorAction SilentlyContinue)
if ($after.Count -ne 1) { throw "$($after.Count) Mateens are open after the update" }
if (Test-Path "$env:LOCALAPPDATA\Mateen\update") { throw "the old installer was not cleared" }
$after | Stop-Process -Force
Get-CimInstance Win32_Process -Filter "CommandLine LIKE '%update-test.py%'" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep 3
if (-not (Test-Path $model)) { throw "the update took the model" }
if (-not (Get-Content "$env:LOCALAPPDATA\Mateen\settings.json" -Raw | ConvertFrom-Json).updates) { throw "the answer was forgotten" }

# 6. Removed: the program goes, the 3 GB stay unless the instructor says otherwise.
Start-Process "$app\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait
$end = (Get-Date).AddSeconds(30)
while ((Test-Path "$app\Mateen.exe") -and (Get-Date) -lt $end) { Start-Sleep 1 }
foreach ($path in "$app\Mateen.exe", $key, $menu, $desktop) { if (Test-Path $path) { throw "left behind: $path" } }
if (Test-Path $app) { throw "left behind: $(Get-ChildItem $app -Recurse | Select-Object -First 5)" }
if (-not (Test-Path $model)) { throw "a silent removal took the model" }
Write-Host "installer passed"
