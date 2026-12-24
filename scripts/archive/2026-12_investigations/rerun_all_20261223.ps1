# Full rerun after analysis 0.1.4 (sub-1 ms digital glitches ignored), 0.1.5 (raw despiking),
# 0.1.6 (positions at cue when the strobe fails) and 0.1.7 (sync window; log trial starts).
# Per session: session figures (keeping each session's recorded power note), lick-regressed decoding
# (standard + extra windows, now with azimuth and per-trial predictions). Then findings, summaries, deck.
$ErrorActionPreference = "Continue"
$repo = "C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui"
$py = "$repo\.venv\Scripts\python.exe"
$rep = "$repo\scripts\reporting"
$data = "N:\MICROSCOPE\Priya\Photometry\data"
$sess = "N:\MICROSCOPE\Priya\Photometry\sessions"
$dec = "N:\MICROSCOPE\Priya\Photometry\decoding"
$fromMin = @{ "PS136_20261221_133126" = 53 }

$h5s = Get-ChildItem "$data\PS13[567]_202612*.h5" | Where-Object { $_.Length -gt 50MB } | Sort-Object Name
"sessions: $($h5s.Count)"
foreach ($f in $h5s) {
    $stem = $f.BaseName; $an, $dd = $stem.Split("_")[0..1]
    "=== $stem"
    $info = Get-ChildItem "$sess\$an\$dd\$stem\*_session_info.json" -ErrorAction SilentlyContinue | Select-Object -First 1
    $note = ""
    if ($info) { $j = [IO.File]::ReadAllText($info.FullName) | ConvertFrom-Json; if ($j.excitation_note) { $note = $j.excitation_note } }
    if ($note) { & $py "$rep\daily_photometry_report.py" session $f.FullName --power-note $note | Select-Object -Last 1 }
    else { & $py "$rep\daily_photometry_report.py" session $f.FullName | Select-Object -Last 1 }
    if ($f.Length -lt 300MB) { "  (short session: no decoding)"; continue }
    $out = "$dec\$dd\lick_regressed"
    $extraArgs = @()
    if ($fromMin.ContainsKey($stem)) { $extraArgs = @("--from-min", $fromMin[$stem]) }
    & $py "$rep\decode_lick_regressed.py" $f.FullName --output $out @extraArgs | Select-String "engaged window|Error|Traceback"
    & $py "$rep\decode_lick_regressed.py" $f.FullName --output $out --extra @extraArgs | Select-String "pre-cue|Error|Traceback"
}
"=== findings"
Get-ChildItem $dec -Directory | Where-Object { $_.Name -match '^202612\d\d$' -and (Test-Path "$($_.FullName)\lick_regressed\lick_regressed_decoding.json") } | ForEach-Object {
    & $py "$rep\helpers\write_findings.py" $_.Name
}
"=== summary 20261223"
$all = $h5s | ForEach-Object { $_.FullName }
$sum = "N:\MICROSCOPE\Priya\Photometry\summary\20261223"
& $py "$rep\summary_position_traces.py" @all --output $sum --tag 20261223 | Select-Object -Last 1
& $py "$rep\summary_decoding.py" --animals PS135 PS136 PS137 --output $sum --tag 20261223 | Select-Object -Last 1
& $py "$rep\summary_confusion.py" --animals PS135 PS136 PS137 --output $sum --tag 20261223 | Select-Object -Last 1
"=== decks"
& $py "$rep\daily_photometry_report.py" decks --animals PS135 PS136 PS137 | Select-Object -Last 5
"DONE"