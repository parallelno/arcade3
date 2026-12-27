$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64') {
    throw 'Arcade3 setup requires 64-bit PowerShell on Windows x64.'
}

$root = Split-Path -Parent $PSScriptRoot
$tools = Join-Path $root 'tools\local'
$pythonHome = Join-Path $root '.venv'
$venv = Join-Path $pythonHome 'env'
$pythonVersion = '3.12.12'
$rustVersion = '1.100.1-x86_64-pc-windows-gnu'
$downloads = Join-Path $tools ('.setup-' + [guid]::NewGuid().ToString('N'))

function Invoke-Checked($program, [string[]] $arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$program $($arguments -join ' ') failed with exit code $LASTEXITCODE."
    }
}

function Get-Download($url, $path, $sha256) {
    Write-Host "Downloading $url"
    if ($url.StartsWith('https://static.rust-lang.org/') -or $url.StartsWith('https://static.crates.io/')) {
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $path
    } else {
        Invoke-Checked curl.exe @('--fail', '--location', '--silent', '--show-error', '--retry', '3', '--output', $path, $url)
    }
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $sha256) {
        throw "SHA-256 mismatch for $url."
    }
}

function Install-Archive($name, $url, $sha256, $folder, [string[]] $required) {
    $destination = Join-Path $tools $name
    if (Test-Path -LiteralPath $destination) {
        foreach ($file in $required) {
            if (-not (Test-Path -LiteralPath (Join-Path $destination $file) -PathType Leaf)) {
                throw "Incomplete $name installation: remove '$destination' and rerun setup."
            }
        }
        return
    }
    $archive = Join-Path $downloads "$name.zip"
    $expanded = Join-Path $downloads $name
    Get-Download $url $archive $sha256
    New-Item -ItemType Directory -Path $expanded | Out-Null
    Invoke-Checked tar.exe @('-xf', $archive, '-C', $expanded)
    $source = if ($folder) { Join-Path $expanded $folder } else { $expanded }
    foreach ($file in $required) {
        if (-not (Test-Path -LiteralPath (Join-Path $source $file) -PathType Leaf)) {
            throw "The $name archive does not contain '$file' in the expected location."
        }
    }
    Move-Item -LiteralPath $source -Destination $destination
    Remove-Item -LiteralPath $archive
}

function Install-LockedCrates($lock, $vendor) {
    foreach ($package in ((Get-Content -LiteralPath $lock -Raw) -split '(?m)^\[\[package\]\]\s*$')) {
        if ($package -notmatch '(?m)^source = ') { continue }
        if ($package -notmatch '(?m)^source = "registry\+https://github\.com/rust-lang/crates\.io-index"\r?$' -or
            $package -notmatch '(?m)^name = "([\w-]+)"\r?$') {
            throw "Unsupported package source or name in $lock."
        }
        $name = $Matches[1]
        if ($package -notmatch '(?m)^version = "([\w.+-]+)"\r?$') { throw "Missing version for $name." }
        $crate = "$name-$($Matches[1])"
        if ($package -notmatch '(?m)^checksum = "([a-f0-9]{64})"\r?$') { throw "Missing checksum for $crate." }
        $checksum = $Matches[1]
        $destination = Join-Path $vendor $crate
        if (Test-Path -LiteralPath (Join-Path $destination '.cargo-checksum.json')) { continue }
        $archive = Join-Path $downloads "$crate.crate"
        Get-Download "https://static.crates.io/crates/$name/$crate.crate" $archive $checksum
        Invoke-Checked tar.exe @('-xf', $archive, '-C', $downloads)
        $source = Join-Path $downloads $crate
        "{`"files`":{},`"package`":`"$checksum`"}" |
            Set-Content -LiteralPath (Join-Path $source '.cargo-checksum.json') -Encoding Ascii
        Move-Item -LiteralPath $source -Destination $destination
        Remove-Item -LiteralPath $archive
    }
}

function Install-Tools {
New-Item -ItemType Directory -Path $downloads -Force | Out-Null
try {
    Install-Archive 'make' `
        'https://github.com/xpack-dev-tools/windows-build-tools-xpack/releases/download/v4.4.1-3/xpack-windows-build-tools-4.4.1-3-win32-x64.zip' `
        '113d4dfdbbc56dc9b865c9f75d38cd0da82f0d7094187e6f7a803fe6eef1d218' `
        'xpack-windows-build-tools-4.4.1-3' 'bin\make.exe'
    Install-Archive 'uv' `
        'https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip' `
        '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f' `
        '' 'uv.exe'
    Install-Archive 'v6clang' `
        'https://github.com/parallelno/v6clang/releases/download/v2026.12.23/v6clang-2026.12.23-windows-x64.zip' `
        '0728b8a046b04b37c1c449358b7ac2cc06ac4000ee1a4f08d1eb15fb1e569658' `
        '' @('bin\clang.exe', 'bin\ld.lld.exe', 'bin\llvm-objcopy.exe')
    Install-Archive 'v6gel' `
        'https://codeload.github.com/parallelno/v6gel/zip/82e2040da7be262d07ed3c40f8af6039f10da5dd' `
        '142f8eb1cd1214220a92d64818b04156cd9f1ab98e8679aa1040cff62cebdd33' `
        'v6gel-82e2040da7be262d07ed3c40f8af6039f10da5dd' 'engine\v6.asm'
    Install-Archive 'v6asm' `
        'https://codeload.github.com/parallelno/v6asm/zip/0693a1461f662398c7d9efd04f241c7a0096a950' `
        '5bbf8385b015f5c255d3f50b6e5bbc6ebe189a26411b6a61a6a03c7db0d774e9' `
        'v6asm-0693a1461f662398c7d9efd04f241c7a0096a950' 'Cargo.lock'
    Install-Archive 'zx0' `
        'https://github.com/emmanuel-marty/salvador/releases/download/1.4.2/salvador_win64_1.4.2.zip' `
        '50f20b55cea86b101d2c04006674c3b4067bdd37a36cf829174db4675d200d0e' `
        '' 'salvador.exe'
    Install-Archive 'v6emul' `
        'https://github.com/parallelno/v6emul/releases/download/v2026.12.25-4feecaa/v6emul-2026.12.26-windows-x86_64.zip' `
        '5761a0bf27f7e5b9f646a365594f428d00a5e07d9b882cb87140f04adb3513f5' `
        '' 'v6emul.exe'
    Install-Archive 'devector' `
        'https://github.com/parallelno/Devector/releases/download/v9.6.5/devector-windows-x64.zip' `
        'c459751e20888294886c37fea5773bdd30bead229b4e0ac473b12518c7ca0b5c' `
        'devector' @('devector.exe', 'SDL3.dll', 'boot\boots.bin')

    Install-Assembler
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $pythonHome 'python'
    $env:UV_CACHE_DIR = Join-Path $pythonHome 'cache'
    $uv = Join-Path $tools 'uv\uv.exe'
    $venvPython = Join-Path $venv 'Scripts\python.exe'
    Invoke-Checked $uv @('--no-config', 'python', 'install', '--no-bin', $pythonVersion)
    if (-not (Test-Path -LiteralPath $venvPython)) {
        Invoke-Checked $uv @('--no-config', 'venv', '--managed-python', '--python', $pythonVersion, $venv)
    }
    Invoke-Checked $uv @('--no-config', 'pip', 'sync', '--python', $venvPython, (Join-Path $PSScriptRoot 'requirements-dev.txt'))
    Write-Host 'Arcade3 dependencies are ready. Run make.cmd from the repository root.'
} finally {
    Remove-Item -LiteralPath $downloads -Recurse
}
}

function Install-Assembler {
    if ((Test-Path "$tools\v6asm\target\release\v6asm.exe") -and
        (Test-Path "$tools\v6asm\target\release\v6fdd.exe")) { return }
    $env:CARGO_HOME = Join-Path $tools 'cargo'
    $env:RUSTUP_HOME = Join-Path $tools 'rustup'
    $env:CARGO_ENCODED_RUSTFLAGS = '-Clink-self-contained=yes'
    $env:CARGO_TARGET_DIR = Join-Path $tools 'v6asm\target'
    $cargo = Join-Path $env:CARGO_HOME 'bin\cargo.exe'
    if (-not (Test-Path -LiteralPath $cargo)) {
        $installer = Join-Path $downloads 'rustup-init.exe'
        Get-Download 'https://static.rust-lang.org/rustup/archive/1.29.0/x86_64-pc-windows-gnu/rustup-init.exe' `
            $installer '03dbaae1d33a4d220bd0d202e5092955dae859c119074192ca513f8c4713fff7'
        Invoke-Checked $installer @('-y', '--no-modify-path', '--profile', 'minimal', '--default-host',
            'x86_64-pc-windows-gnu', '--default-toolchain', 'none')
    }
    $rustup = Join-Path $env:CARGO_HOME 'bin\rustup.exe'
    Invoke-Checked $rustup @('toolchain', 'install', $rustVersion, '--profile', 'minimal', '--no-self-update')
    $vendor = Join-Path $env:CARGO_HOME 'vendor'
    New-Item -ItemType Directory -Path $vendor -Force | Out-Null
    # Fetch the lockfile's checksummed archives without depending on Cargo's Windows TLS backend.
    Install-LockedCrates (Join-Path $tools 'v6asm\Cargo.lock') $vendor
    $cargoConfig = Join-Path $downloads 'arcade3-cargo.toml'
    $config = @"
[source.crates-io]
replace-with = "local-crates"
[source.local-crates]
directory = $(ConvertTo-Json $vendor -Compress)
"@
    [System.IO.File]::WriteAllText($cargoConfig, $config)
    Invoke-Checked $cargo @("+$rustVersion", 'build', '--locked', '--offline', '--release', '--config', $cargoConfig, '--manifest-path',
        (Join-Path $tools 'v6asm\Cargo.toml'), '-p', 'v6asm', '-p', 'v6fdd')

}

Install-Tools
