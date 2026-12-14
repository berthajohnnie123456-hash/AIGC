# Rebuild in a fresh directory, keeping the previous accepted GLBs untouched.
$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")
$previous = $env:FORMA_REPAIR_RUN
$previousBlas = $env:OPENBLAS_NUM_THREADS
try {
    $env:FORMA_REPAIR_RUN = "repair-" + [guid]::NewGuid().ToString("N")
    $env:OPENBLAS_NUM_THREADS = '1'
    $qa = Join-Path $PWD ".tools/qa/Scripts/python.exe"
    function Invoke-FormaRepairStage {
        & $qa -B -X utf8 -u @args
        if ($LASTEXITCODE -ne 0) { throw "Repair stage failed $args" }
    }
    Write-Output "outputs/$env:FORMA_REPAIR_RUN"
    Invoke-FormaRepairStage quality/repair_tests.py
    foreach ($name in "sheep", "villa") {
        Invoke-FormaRepairStage quality/repair.py $name 3 --step 240
        Invoke-FormaRepairStage quality/relax.py $name
        Invoke-FormaRepairStage quality/retexture.py $name unwrap
        Invoke-FormaRepairStage quality/retexture.py $name transfer
        Invoke-FormaRepairStage quality/repair_review.py $name
    }
    Invoke-FormaRepairStage quality/retexture.py villa dual
    Invoke-FormaRepairStage quality/repair_review.py villa dual
    wsl.exe -d ubuntu22 --exec bash -c 'source inference/env.sh && python quality/perceptual.py "$1"' -- "outputs/$env:FORMA_REPAIR_RUN"
    if ($LASTEXITCODE -ne 0) { throw "Local scoring failed" }
    Invoke-FormaRepairStage quality/repair_report.py
} finally {
    $env:FORMA_REPAIR_RUN = $previous
    $env:OPENBLAS_NUM_THREADS = $previousBlas
    Pop-Location
}
