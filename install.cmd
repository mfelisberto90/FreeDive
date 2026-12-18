@echo off
rem FreeDive installer for Windows: runs install.ps1 without changing your PowerShell execution policy.
rem Usage: install.cmd [-NoPlugin] [-Doctor] [-Uninstall] [-Yes]
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
exit /b %ERRORLEVEL%
