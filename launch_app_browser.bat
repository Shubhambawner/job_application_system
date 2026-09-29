@echo off
REM Launches the persistent Application browser on CDP port 9222.
REM Keep this window open while the ecosystem runs.
cd /d "%~dp0"
python -m job_application_agent.launch_browser --role app --headful
pause
