$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$env:PIP_PROGRESS_BAR = "off"

function Invoke-Checked {
    $command, $arguments = $args
    & $command @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$command завершился с кодом $LASTEXITCODE"
    }
}

Push-Location $PSScriptRoot
try {
    if ($env:VGEN_PYTHON) {
        Invoke-Checked $env:VGEN_PYTHON -m venv .venv
    } else {
        if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
            throw "Установите Python 3.12 с Python Launcher или задайте VGEN_PYTHON."
        }
        Invoke-Checked py -3.12 -m venv .venv
    }
    $python = ".\.venv\Scripts\python.exe"
    Invoke-Checked $python -m pip install -r "упаковка/requirements-product.txt"
    Invoke-Checked $python "упаковка/assets.py" --windows
    Invoke-Checked $python "генератор/tools/episode.py" doctor
} finally {
    Pop-Location
}
