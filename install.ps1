<#
FreeDive installer for Windows 10 and 11.

  .\install.cmd               install or update, then register the plugin with Claude Code
  .\install.cmd -NoPlugin     install the engine only (used by /freedive:setup)
  .\install.cmd -Doctor       only run the checks
  .\install.cmd -Uninstall    remove FreeDive's environment (and the plugin, if registered)
  .\install.cmd -Yes          answer yes to every question
  .\install.cmd -Voice        also set up voice (push-to-talk, speech-to-text on this computer)
  .\install.cmd -NoVoice      skip the voice question

No administrator rights. Everything goes into %LOCALAPPDATA%\FreeDive (or $env:FREEDIVE_HOME).
It sets one user environment variable, FREEDIVE_PYTHON, so Claude Code can start FreeDive.
#>
[CmdletBinding()]
param(
  [switch]$NoPlugin,
  [switch]$Doctor,
  [switch]$Uninstall,
  [switch]$Yes,
  [switch]$Voice,
  [switch]$NoVoice
)
# Continue, not Stop: in Windows PowerShell 5.1 a native command writing to a
# redirected stderr would otherwise abort the script. Exit codes are checked instead.
$ErrorActionPreference = 'Continue'
$RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$FdHome = if ($env:FREEDIVE_HOME) { $env:FREEDIVE_HOME } else { Join-Path $env:LOCALAPPDATA 'FreeDive' }
$Venv = Join-Path $FdHome 'venv'
$PyVenv = Join-Path $Venv 'Scripts\python.exe'

function Step($t) { Write-Host "==> $t" -ForegroundColor Cyan }
function Ok($t)   { Write-Host "  [ok] $t" -ForegroundColor Green }
function Warn($t) { Write-Host "  [!]  $t" -ForegroundColor Yellow }
function Die($t)  { Write-Host "  [x]  $t" -ForegroundColor Red; exit 1 }
function Ask($q) {
  if ($Yes) { return $true }
  $r = Read-Host "  $q [y/N]"
  return $r -match '^[Yy]'
}
function Has($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

Write-Host ""
Write-Host "  FreeDive  - Claude sees your screen and drives it, built on Freefall" -ForegroundColor White
Write-Host ""

if ($Doctor) {
  if (-not (Test-Path $PyVenv)) { Die "FreeDive is not installed yet: run install.cmd" }
  & $PyVenv -m freedive doctor
  exit $LASTEXITCODE
}

if ($Uninstall) {
  Step 'Removing FreeDive'
  if (Has 'claude') {
    claude plugin uninstall freedive@freedive *> $null; if ($LASTEXITCODE -eq 0) { Ok 'plugin removed from Claude Code' }
    claude plugin marketplace remove freedive *> $null
  }
  [Environment]::SetEnvironmentVariable('FREEDIVE_PYTHON', $null, 'User')
  Ok 'removed the FREEDIVE_PYTHON user variable'
  if ((Test-Path $FdHome) -and (Ask "Delete $FdHome (FreeDive's Python environment)?")) {
    Remove-Item -Recurse -Force $FdHome
    Ok "deleted $FdHome"
  }
  exit 0
}

# 1. Python 3.11+ ----------------------------------------------------------------
Step 'Looking for Python 3.11 or newer'
function Find-Python {
  $probe = 'import sys; print(sys.executable) if sys.version_info >= (3, 11) else sys.exit(1)'
  if (Has 'py') {
    foreach ($v in '3.13', '3.12', '3.11') {
      $exe = & py "-$v" -c $probe 2>$null
      if ($LASTEXITCODE -eq 0 -and $exe) { return "$exe".Trim() }
    }
  }
  foreach ($c in 'python3', 'python') {
    if (Has $c) {
      $exe = & $c -c $probe 2>$null
      if ($LASTEXITCODE -eq 0 -and $exe) { return "$exe".Trim() }
    }
  }
  return $null
}
$Py = Find-Python
if (-not $Py) {
  Warn 'Python 3.11+ was not found.'
  if ((Has 'winget') -and (Ask 'Install Python 3.12 now with winget (from python.org, for this user)?')) {
    winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --silent
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $Py = Find-Python
  }
  if (-not $Py) { Die 'Install Python 3.12 from https://www.python.org/downloads/windows/ (tick "Add python.exe to PATH"), then run install.cmd again' }
}
Ok "$(& $Py --version) at $Py"

# 2. Environment ------------------------------------------------------------------
Step "Installing into $Venv"
New-Item -ItemType Directory -Force -Path $FdHome | Out-Null
if (-not (Test-Path $PyVenv)) {
  & $Py -m venv $Venv
  if ($LASTEXITCODE -ne 0) { Die 'could not create the Python environment' }
  Ok 'created the Python environment'
} else {
  Ok 'reusing the existing environment'
}
& $PyVenv -m pip install --quiet --disable-pip-version-check --upgrade pip
Write-Host '  installing FreeDive and Freefall v0.3.0 (pinned), this can take a minute...'
if (-not (Has 'git')) { Die 'git is needed to fetch the pinned Freefall release. Install Git for Windows (Claude Code needs it too): https://git-scm.com/download/win' }
& $PyVenv -m pip install --quiet --disable-pip-version-check --upgrade (Join-Path $RepoDir 'server')
if ($LASTEXITCODE -ne 0) { Die 'pip install failed (see the messages above)' }
Ok "freedive $(& $PyVenv -m freedive version)"

# 2b. Voice (optional) -------------------------------------------------------------
$WantVoice = $Voice
if (-not $Voice -and -not $NoVoice) {
  & $PyVenv -c "import sounddevice, onnx_asr" 2>$null
  if ($LASTEXITCODE -eq 0) { $WantVoice = $true }
  elseif (Ask 'Set up voice? Hold Ctrl+Space anywhere and speak; speech is transcribed on this computer (downloads about 250 MB)') { $WantVoice = $true }
}
if ($WantVoice) {
  Step 'Setting up voice'
  & $PyVenv -m pip install --quiet --disable-pip-version-check --upgrade "$(Join-Path $RepoDir 'server')[voice]"
  if ($LASTEXITCODE -ne 0) { Warn 'voice packages failed to install (see the messages above)' }
  else {
    Ok 'voice packages installed'
    & $PyVenv -m freedive voice install
    if ($LASTEXITCODE -eq 0) { Ok 'speech model ready (nothing leaves this computer to transcribe)' }
    else { Warn "the speech model did not download. Try later: $PyVenv -m freedive voice install" }
  }
}

# 3. Let Claude Code find it --------------------------------------------------------
[Environment]::SetEnvironmentVariable('FREEDIVE_PYTHON', $PyVenv, 'User')
$env:FREEDIVE_PYTHON = $PyVenv
Ok 'set the FREEDIVE_PYTHON user variable (Claude Code uses it to start FreeDive)'

# 4. Claude Code plugin ---------------------------------------------------------------
if (-not $NoPlugin) {
  Step 'Adding the plugin to Claude Code'
  if (Has 'claude') {
    claude plugin marketplace add "$RepoDir" *> $null
    if ($LASTEXITCODE -ne 0) { claude plugin marketplace update freedive *> $null }
    claude plugin install freedive@freedive *> $null
    if ($LASTEXITCODE -eq 0) { Ok 'plugin freedive@freedive installed' }
    else {
      claude plugin update freedive@freedive *> $null
      if ($LASTEXITCODE -eq 0) { Ok 'plugin updated' }
      else { Warn "could not install the plugin automatically. In Claude Code run: /plugin marketplace add $RepoDir  then  /plugin install freedive@freedive" }
    }
  } else {
    Warn "the claude command was not found. In Claude Code run: /plugin marketplace add $RepoDir  then  /plugin install freedive@freedive"
  }
}

# 5. Checks ------------------------------------------------------------------------
Step 'Running the checks'
& $PyVenv -m freedive doctor

Write-Host ''
Write-Host 'Done. Close and reopen Claude Code (it must see FREEDIVE_PYTHON), then try:' -ForegroundColor Green
Write-Host '  /freedive:look                           what is on my screen?'
Write-Host '  /freedive:do open the Downloads folder   plan it in dry-run, then ask to drive'
Write-Host '  /freedive:voice                          hands-free: hold Ctrl+Space and speak'
Write-Host ''
Write-Host 'Stop at any time: press Esc twice. Touching the mouse or keyboard pauses FreeDive.'
