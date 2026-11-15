$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$executable = Join-Path $root 'runtime/Path{space}of{space}Building-PoE2.exe'
$previousDirectory = $env:POB_CODEX_BRIDGE_DIR
try {
    if (-not $env:POB_CODEX_BRIDGE_DIR) {
        $env:POB_CODEX_BRIDGE_DIR = Join-Path $env:LOCALAPPDATA 'PoB2CodexBridge'
    }
    New-Item -ItemType Directory -Path $env:POB_CODEX_BRIDGE_DIR -Force | Out-Null
    $directoryArgument = '"' + $env:POB_CODEX_BRIDGE_DIR.TrimEnd('\') + '"'
    Start-Process -FilePath $executable -WorkingDirectory $root -ArgumentList '--codex-bridge', $directoryArgument
} finally {
    $env:POB_CODEX_BRIDGE_DIR = $previousDirectory
}
