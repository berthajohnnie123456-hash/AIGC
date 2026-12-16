$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:UV_PYTHON_INSTALL_DIR = "$PSScriptRoot\.tools\python"
$env:UV_CACHE_DIR = "$PSScriptRoot\.tools\uv-cache"
$env:UV_PYTHON_BIN_DIR = "$PSScriptRoot\.tools\bin"
$env:UV_SYSTEM_CERTS = 'true'
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    $embedded = Join-Path $HOME '.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin'
    if (Test-Path -LiteralPath "$embedded\node.exe") { $env:Path = "$embedded;$env:Path" }
    else { throw 'Install Node.js 22.12+ or 24 first.' }
}
$uv = '.\.tools\uv-bin\bin\uv.exe'
if (-not (Test-Path -LiteralPath $uv)) {
    if (Get-Command uv -ErrorAction SilentlyContinue) { $uv = 'uv' }
    else {
        python -m pip install --target .tools/uv-bin uv==0.13.15 --disable-pip-version-check
        if ($LASTEXITCODE -ne 0) { throw 'uv installation failed' }
    }
}
& $uv sync --locked
if ($LASTEXITCODE -ne 0) { throw 'Python setup failed' }
if (-not (Test-Path -LiteralPath '.tools/qa/Scripts/python.exe')) {
    & $uv venv --python .venv/Scripts/python.exe .tools/qa
    if ($LASTEXITCODE -ne 0) { throw 'Repair environment creation failed' }
}
& $uv pip install --python .tools/qa/Scripts/python.exe --no-deps -r quality/requirements-win.lock
if ($LASTEXITCODE -ne 0) { throw 'Repair dependencies failed' }
$pnpm = '.tools/pnpm/package/bin/pnpm.cjs'
if (-not (Test-Path -LiteralPath $pnpm)) {
    $pm = Invoke-RestMethod 'https://registry.npmjs.org/pnpm/10.28.2'
    New-Item -ItemType Directory -Path .tools/pnpm -Force | Out-Null
    Invoke-WebRequest 'https://registry.npmjs.org/pnpm/-/pnpm-10.28.2.tgz' -OutFile .tools/pnpm.tgz -UseBasicParsing
    $hash = [Convert]::ToBase64String([System.Security.Cryptography.SHA512]::Create().ComputeHash([IO.File]::ReadAllBytes((Resolve-Path .tools/pnpm.tgz))))
    if ("sha512-$hash" -ne $pm.dist.integrity) { throw 'Integrity check failed' }
    tar -xzf .tools/pnpm.tgz -C .tools/pnpm
    if ($LASTEXITCODE -ne 0) { throw 'pnpm extraction failed' }
}
node $pnpm --dir web install --frozen-lockfile
if ($LASTEXITCODE -ne 0) { throw 'Web dependencies failed' }
node $pnpm --dir web build
if ($LASTEXITCODE -ne 0) { throw 'Web build failed' }
Write-Output 'Ready. Run .\start.cmd'
