# Installs Mateen as an instructor would, brings the real model with the button, updates, and removes it. Uses the internet.
param([string]$Setup, [string]$Results)
$ErrorActionPreference = "Stop"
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
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$wizard = Start-Process $Setup -ArgumentList "/LANG=ar" -PassThru
Start-Sleep 6
$size = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$image = New-Object System.Drawing.Bitmap $size.Width, $size.Height
[System.Drawing.Graphics]::FromImage($image).CopyFromScreen(0, 0, 0, 0, $image.Size)
$image.Save("$Results\setup.png")
Get-CimInstance Win32_Process -Filter "ParentProcessId=$($wizard.Id)" | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Stop-Process -Id $wizard.Id -Force -ErrorAction SilentlyContinue
Start-Sleep 2

# 2. Installed for this user only.
if ($code = Invoke-Setup "install") { throw "the installer ended with $code" }
foreach ($path in "$app\Mateen.exe", "$app\LICENSE.txt", $key, $menu, $desktop) { if (-not (Test-Path $path)) { throw "missing: $path" } }

# 3. The button brings the real model, with a stop on the way, and the model starts.
$got = Invoke-Get "get"
Write-Host "model: $((Get-Item $model).Length) bytes in $($got.seconds) seconds, went on after $($got.kept)"
if ($got.kept -lt 50000000) { throw "the stop lost what had come" }

# 4. An update while Mateen is open is refused; then it goes through, old parts go, the model stays.
$folder = Join-Path $env:RUNNER_TEMP "open"
New-Item -ItemType Directory -Force $folder | Out-Null
$open = Start-Process "$app\Mateen.exe" -PassThru
Start-Sleep 8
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

# 5. Removed: the program goes, the 3 GB stay unless the instructor says otherwise.
Start-Process "$app\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES" -Wait
$end = (Get-Date).AddSeconds(30)
while ((Test-Path "$app\Mateen.exe") -and (Get-Date) -lt $end) { Start-Sleep 1 }
foreach ($path in "$app\Mateen.exe", $key, $menu, $desktop) { if (Test-Path $path) { throw "left behind: $path" } }
if (Test-Path $app) { throw "left behind: $(Get-ChildItem $app -Recurse | Select-Object -First 5)" }
if (-not (Test-Path $model)) { throw "a silent removal took the model" }
Write-Host "installer passed"
