@echo off
rem One command to start Pramaan DMS. Options: -Build, -NoBrowser, -Stop (see start.ps1).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
