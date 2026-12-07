$ErrorActionPreference = "Stop"

$RawUrl = if ($env:SUNO_CLI_RAW_URL) { $env:SUNO_CLI_RAW_URL } else { "https://raw.githubusercontent.com/Ouyang-Yu/suno-cli/main/src/suno_mcp/cli.py" }
$BaseDir = Join-Path $env:LOCALAPPDATA "suno-cli"
$BinDir = Join-Path $BaseDir "bin"
$ScriptPath = Join-Path $BaseDir "suno_mcp.py"

$PyCmd = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
  & py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
  if ($LASTEXITCODE -eq 0) { $PyCmd = "py -3" }
}
if (-not $PyCmd -and (Get-Command python -ErrorAction SilentlyContinue)) {
  & python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
  if ($LASTEXITCODE -eq 0) { $PyCmd = "python" }
}
if (-not $PyCmd) {
  throw "Python 3.10+ is required. Install Python from https://www.python.org/downloads/ and retry."
}

New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
Write-Host "Downloading suno-cli to $ScriptPath ..."
Invoke-WebRequest -Uri $RawUrl -OutFile $ScriptPath -UseBasicParsing

$Wrapper = "@echo off`r`n$PyCmd `"$ScriptPath`" %*`r`n"
Set-Content -Path (Join-Path $BinDir "suno-mcp.cmd") -Value $Wrapper -Encoding ASCII
Set-Content -Path (Join-Path $BinDir "suno-cli.cmd") -Value $Wrapper -Encoding ASCII

$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
if (-not ($UserPath -split ";" | Where-Object { $_ -eq $BinDir })) {
  $NewPath = if ($UserPath) { "$UserPath;$BinDir" } else { $BinDir }
  [Environment]::SetEnvironmentVariable("Path", $NewPath, "User")
  $env:Path = "$env:Path;$BinDir"
  Write-Host "Added $BinDir to User PATH. Restart your terminal if needed."
}

Write-Host "Installed suno-mcp and suno-cli in $BinDir"
Write-Host "Next: run 'suno-mcp login' once to authorize Suno."
