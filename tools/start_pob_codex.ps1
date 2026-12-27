param([switch]$NoGameLog)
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
    $pob = Start-Process -FilePath $executable -WorkingDirectory $root -ArgumentList '--codex-bridge', $directoryArgument -PassThru
    if (-not $NoGameLog) {
        $python = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($python) {
            Start-Process -FilePath $python.Source -WorkingDirectory $root -WindowStyle Hidden -ArgumentList '-B', 'tools/pob_log.py', '--follow-pid', $pob.Id
        } else {
            Write-Warning 'Python unavailable. PoB started without game log collection.'
        }
    }
} finally {
    $env:POB_CODEX_BRIDGE_DIR = $previousDirectory
}
