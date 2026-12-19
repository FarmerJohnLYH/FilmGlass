$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
python -m PyInstaller --clean --noconfirm --onefile --windowed --name FilmGlass --add-data "glass.png:." Film.py
if ($LASTEXITCODE) { throw "Build failed" }
