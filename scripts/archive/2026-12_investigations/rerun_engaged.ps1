$env:PYTHONPATH = "C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\src"
$py = "C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\.venv\Scripts\python.exe"
$decScript = "C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\scripts\reporting\decode_lick_regressed.py"
$scratch = "C:\Users\SabatiniLab\AppData\Local\Temp\claude\179e1046909c5be2\75562561-0650-44ac-a1f6-4ea8ae924b78\scratchpad"
$decRoot = "N:\MICROSCOPE\Priya\Photometry\decoding"
$dataRoot = "N:\MICROSCOPE\Priya\Photometry\data"
# NB PowerShell variable names are case-insensitive: keep every name distinct ignoring case.
$dayList = "20261204","20261207","20261208","20261209","20261210","20261211","20261214","20261216","20261217","20261218"
foreach ($day in $dayList) {
    $outDir = Join-Path $decRoot "$day\lick_regressed"
    $stems = (Get-Content (Join-Path $outDir "lick_regressed_decoding.json") -Raw | ConvertFrom-Json).results.PSObject.Properties.Name
    if (-not $stems) { "SKIP $day (no stems)"; continue }
    $h5 = $stems | ForEach-Object { Join-Path $dataRoot "$_.h5" }
    "=== $day : $($stems -join ', ')"
    & $py $decScript $h5 --output $outDir | Select-String "engaged window|hit trials"
    & $py (Join-Path $scratch "write_findings.py") $day
}
"=== 20261221 merge"
& $py (Join-Path $scratch "merge_dec2.py")
& $py (Join-Path $scratch "write_findings.py") 20261221
& $py (Join-Path $scratch "append_1221_notes.py")
"ALL DONE"
