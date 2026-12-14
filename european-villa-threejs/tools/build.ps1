# Rebuild the offline entry app.js from src/.
# Node / esbuild are only needed for rebuilding; the page itself runs offline.
# Uses the workspace web/node_modules esbuild if present, otherwise esbuild from PATH.

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$workspace = Split-Path -Parent $root

$esbuildCmd = Join-Path $workspace 'web\node_modules\.bin\esbuild.cmd'
$nodePaths = Join-Path $workspace 'web\node_modules'

if (-not (Test-Path $esbuildCmd)) {
  $found = Get-Command esbuild -ErrorAction SilentlyContinue
  if (-not $found) {
    throw 'esbuild not found. Install esbuild or restore web/node_modules in the workspace.'
  }
  $esbuildCmd = $found.Source
  $nodePaths = ''
}

Push-Location $root
try {
  $buildArgs = @(
    'src/main.js',
    '--bundle',
    '--format=iife',
    '--target=es2020',
    '--minify',
    '--legal-comments=none',
    '--outfile=app.js'
  )
  $previousNodePath = $env:NODE_PATH
  try {
    if ($nodePaths -and (Test-Path $nodePaths)) {
      $env:NODE_PATH = (Resolve-Path $nodePaths).Path
    }
    & $esbuildCmd @buildArgs
    if ($LASTEXITCODE -ne 0) { throw "esbuild failed with exit code $LASTEXITCODE" }
  }
  finally {
    $env:NODE_PATH = $previousNodePath
  }
  $sizeKb = [math]::Round((Get-Item 'app.js').Length / 1KB, 1)
  Write-Host "Built app.js ($sizeKb KB)"
}
finally {
  Pop-Location
}
