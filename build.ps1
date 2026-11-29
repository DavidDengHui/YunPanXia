param(
    [switch]$LiteOnly,
    [switch]$FullOnly
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$python = if ($env:PYTHON) { $env:PYTHON } else { "python" }

if ($LiteOnly -and $FullOnly) {
    throw "LiteOnly and FullOnly cannot be used together."
}

& $python -c "import struct, sys; assert sys.version_info >= (3, 10), 'Python 3.10+ required'; assert struct.calcsize('P') == 8, '64-bit Python required'; import PyInstaller, PySide6, websocket"
if ($LASTEXITCODE -ne 0) {
    throw "Build dependencies are missing. Run: $python -m pip install -r requirements.txt"
}

Push-Location $PSScriptRoot
try {
    & $python make_icon.py
    if ($LASTEXITCODE -ne 0) { throw "Icon generation failed." }

    if (-not $LiteOnly) {
        & $python -m PyInstaller --noconfirm --clean `
            --distpath dist-onefile --workpath build-onefile `
            build-ypx/YunPanXia-onefile.spec
        if ($LASTEXITCODE -ne 0) { throw "Full build failed." }
    }

    if (-not $FullOnly) {
        & $python -m PyInstaller --noconfirm --clean `
            --distpath dist-lite --workpath build-lite `
            build-ypx/YunPanXia-lite.spec
        if ($LASTEXITCODE -ne 0) { throw "Lite build failed." }
    }

    $artifacts = @()
    if (-not $LiteOnly) { $artifacts += "dist-onefile/YunPanXia.exe" }
    if (-not $FullOnly) { $artifacts += "dist-lite/YunPanXia-Lite.exe" }
    foreach ($artifact in $artifacts) {
        $item = Get-Item -LiteralPath $artifact
        $hash = (Get-FileHash -LiteralPath $artifact -Algorithm SHA256).Hash.ToLower()
        [pscustomobject]@{
            File = $artifact
            Bytes = $item.Length
            SHA256 = $hash
        }
    }
}
finally {
    Pop-Location
}
