param([string]$Components, [switch]$Embed, [string]$Destination="dist")
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$options=@('--noconfirm','--onefile','--windowed','--noupx','--name','FilmGlass','--distpath',$Destination,'--workpath',"$Destination/.build",'--specpath',$PSScriptRoot,'--icon','FilmGlass.ico','--version-file','version.txt')
foreach ($item in 'glass.png','logo32.png','FilmGlass.ico','GUIDE.txt','LICENSE','titles.example.json'){
    $options+=@('--add-data',"$($PSScriptRoot)/$($item):.")
}
if ($Components) {
    $base=(Resolve-Path $Components).Path
    $options+=@('--add-data',"$base/licenses:licenses")
    if ($Embed) {
        $options+=@('--add-data',"$base/runtime:runtime")
    }
} elseif ($Embed) { throw 'Provide a component directory with -Components' }
python -m PyInstaller @options Film.py
if ($LASTEXITCODE) { throw 'Build failed' }
