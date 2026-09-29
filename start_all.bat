@echo off
REM Master launcher for the Autonomous Job Application Ecosystem.
REM Double-click this file, or run from cmd: start_all.bat [--apps dashboard,search] [--mode dev]
cd /d "%~dp0"
python start_all.py %*
