$env:PYTHONPATH = "C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\src"
$py = "C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\.venv\Scripts\python.exe"
$decScript = "C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\scripts\reporting\decode_lick_regressed.py"
$repDir = "C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\scripts\reporting"
$decRoot = "N:\MICROSCOPE\Priya\Photometry\decoding"
$dataRoot = "N:\MICROSCOPE\Priya\Photometry\data"
$dayList = "20261204","20261207","20261208","20261209","20261210","20261211","20261214","20261216","20261217","20261218"
foreach ($day in $dayList) {
    $outDir = Join-Path $decRoot "$day\lick_regressed"
    $stems = (Get-Content (Join-Path $outDir "lick_regressed_decoding.json") -Raw | ConvertFrom-Json).results.PSObject.Properties.Name
    if (-not $stems) { "SKIP $day"; continue }
    $h5 = $stems | ForEach-Object { Join-Path $dataRoot "$_.h5" }
    "=== $day : $($stems -join ', ')"
    & $py $decScript $h5 --extra --output $outDir | Select-String "lick-free|hit trials"
}
$outDir = Join-Path $decRoot "20261221\lick_regressed"
"=== 20261221 PS137 (standard windows, then extra)"
& $py $decScript (Join-Path $dataRoot "PS137_20261221_152247.h5") --output $outDir | Select-String "engaged window|hit trials"
& $py $decScript (Join-Path $dataRoot "PS137_20261221_152247.h5") --extra --output $outDir | Select-String "lick-free|hit trials"
& $py (Join-Path "C:\Users\SabatiniLab\AppData\Local\Temp\claude\179e1046909c5be2\75562561-0650-44ac-a1f6-4ea8ae924b78\scratchpad" "write_findings.py") 20261221
& $py (Join-Path "C:\Users\SabatiniLab\AppData\Local\Temp\claude\179e1046909c5be2\75562561-0650-44ac-a1f6-4ea8ae924b78\scratchpad" "append_1221_notes.py")
"=== 20261221 PS135"
& $py $decScript (Join-Path $dataRoot "PS135_20261221_114550.h5") --extra --output $outDir | Select-String "lick-free|hit trials"
"=== 20261221 PS136 from min 53"
& $py $decScript (Join-Path $dataRoot "PS136_20261221_133126.h5") --from-min 53 --extra --output $outDir | Select-String "lick-free|hit trials"
"=== summaries"
& $py (Join-Path $repDir "summary_decoding.py") --animals PS135 PS136 PS137 --output N:\MICROSCOPE\Priya\Photometry\summary\20261218 --tag 20261218 --through 20261218
& $py (Join-Path $repDir "summary_decoding.py") --animals PS135 PS136 PS137 --output N:\MICROSCOPE\Priya\Photometry\summary\20261221 --tag 20261221
& $py (Join-Path $repDir "daily_photometry_report.py") deck --animals PS135 PS136 PS137 --output N:\MICROSCOPE\Priya\Photometry\photometry_PS135-137_per_session.pptx
"ALL DONE"
