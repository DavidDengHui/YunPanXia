param(
    [switch]$LiteOnly,
    [switch]$FullOnly,
    [switch]$Setup
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$python = if ($env:PYTHON) { $env:PYTHON } else { "python" }
$appVersion = "1.0.0"

if (($LiteOnly -and $FullOnly) -or ($Setup -and ($LiteOnly -or $FullOnly))) {
    throw "LiteOnly, FullOnly and Setup cannot be combined."
}

& $python -c "import struct, sys; assert sys.version_info >= (3, 10), 'Python 3.10+ required'; assert struct.calcsize('P') == 8, '64-bit Python required'; import PyInstaller, PySide6, websocket"
if ($LASTEXITCODE -ne 0) {
    throw "Build dependencies are missing. Run: $python -m pip install -r requirements.txt"
}

Push-Location $PSScriptRoot
try {
    & $python make_icon.py
    if ($LASTEXITCODE -ne 0) { throw "Icon generation failed." }

    if ($Setup) {
        & $python -m PyInstaller --noconfirm --clean `
            --distpath dist-small --workpath build-small `
            build-ypx/YunPanXia.spec
        if ($LASTEXITCODE -ne 0) { throw "Setup payload build failed." }

        $iscc = if ($env:ISCC) { $env:ISCC } else { $null }
        if (-not $iscc) {
            $candidates = @(
                "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
                "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
                "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
            )
            $iscc = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
        }
        if (-not $iscc) {
            throw "Inno Setup 6 was not found. Install it or set the ISCC environment variable."
        }

        & $iscc (Join-Path $PSScriptRoot "installer.iss")
        if ($LASTEXITCODE -ne 0) { throw "Setup compilation failed." }
    } else {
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
    }

    $artifacts = @()
    if ($Setup) {
        $artifacts += "installer/YunPanXia_Setup_$appVersion.exe"
    } else {
        if (-not $LiteOnly) { $artifacts += "dist-onefile/YunPanXia.exe" }
        if (-not $FullOnly) { $artifacts += "dist-lite/YunPanXia-Lite.exe" }
    }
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
