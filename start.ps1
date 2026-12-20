$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) {
    py -3.11 -m venv .venv
    if ($LASTEXITCODE) { throw 'Install Python 3.11 first.' }
}
& $python -c "import streamlit,jsonschema,requests,numpy"
if ($LASTEXITCODE) {
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
}
& $python -X utf8 -m streamlit run app.py --server.address 127.0.0.1 --server.port 8503
