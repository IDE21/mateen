# Runs the packed Mateen.exe on this computer: window, model, report, two ways of ending it, then the same course from PDF files.
param([string]$App, [string]$Model, [string]$Example, [string]$Results)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force $Results | Out-Null
# Instructors keep their files in folders like this one. Built from code points: Windows PowerShell may read this file as ANSI.
$arabic = -join [char[]](0x0645, 0x0644, 0x0641, 0x0627, 0x062A, 0x20, 0x0627, 0x0644, 0x0645, 0x0642, 0x0631, 0x0631)

function New-Case([string]$name) {
    $folder = Join-Path $env:RUNNER_TEMP "$name $arabic"
    New-Item -ItemType Directory -Force $folder | Out-Null
    Copy-Item "$Example\course.toml", "$Example\grades.xlsx" $folder
    Get-ChildItem $Example -Filter *.docx | Where-Object Name -in "specification.docx", "questions.docx" | Copy-Item -Destination $folder
    Copy-Item $Model (Join-Path $folder "model.gguf")
    $folder
}
function Get-Engines { @(Get-Process llama-server -ErrorAction SilentlyContinue).Count }
function Wait-Result([string]$folder) {
    $file = Join-Path $folder "result.json"
    foreach ($i in 1..180) { if (Test-Path $file) { Start-Sleep 1; return }; Start-Sleep 1 }
    throw "no result after 180 seconds"
}
function Save-Screen([string]$to) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $size = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $image = New-Object System.Drawing.Bitmap $size.Width, $size.Height
    [System.Drawing.Graphics]::FromImage($image).CopyFromScreen(0, 0, 0, 0, $image.Size)
    $image.Save($to)
}

# 1. The whole job, then the window closes while the model is working again.
$case = New-Case "whole"
$run = Start-Process $App -ArgumentList "--self-test", "`"$case`"" -PassThru
try { Wait-Result $case } finally { Save-Screen "$Results\window.png" }
if (-not $run.WaitForExit(60000)) { throw "Mateen did not close" }
Copy-Item (Join-Path $case "result.json") "$Results\whole.json"
Get-ChildItem $case -Directory | Copy-Item -Destination $Results -Recurse
$whole = Get-Content "$Results\whole.json" -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not $whole.ok) { throw "self-test failed: $($whole.error) $($whole.status.problems) $($whole.status.notes)" }
if ($whole.status.outputs -notcontains "drafts.xlsx" -and -not $whole.status.notes) { throw "the model gave nothing and said nothing" }
Start-Sleep 1
if (Get-Engines) { throw "the model outlived a closed window" }

# 2. Mateen is ended by force while the model is running.
$case = New-Case "force"
$run = Start-Process $App -ArgumentList "--self-test", "`"$case`"", "--hold" -PassThru
Wait-Result $case
Write-Host "engines before force: $(Get-Engines)"
$before = Get-Engines
Stop-Process -Id $run.Id -Force
Start-Sleep 3
Write-Host "engines after force: $(Get-Engines)"
if ($before -ne 1) { throw "the model was not running, so this proves nothing" }
if (Get-Engines) { throw "the model outlived Mateen" }

# 3. The same course from PDF files.
$case = New-Case "pdf"
Remove-Item "$case\*.docx"
Copy-Item "$Example\pdf\*.pdf" $case
$run = Start-Process $App -ArgumentList "--self-test", "`"$case`"" -PassThru
Wait-Result $case
if (-not $run.WaitForExit(60000)) { throw "Mateen did not close" }
Copy-Item (Join-Path $case "result.json") "$Results\pdf.json"
$pdf = Get-Content "$Results\pdf.json" -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not $pdf.ok) { throw "PDF files: $($pdf.error) $($pdf.status.problems)" }
if (Compare-Object @($pdf.read.PSObject.Properties | ForEach-Object { "$($_.Name)=$($_.Value)" }) @($whole.read.PSObject.Properties | ForEach-Object { "$($_.Name)=$($_.Value)" })) { throw "PDF and Word files were not read the same" }
Write-Host "passed in $($whole.seconds) seconds"
