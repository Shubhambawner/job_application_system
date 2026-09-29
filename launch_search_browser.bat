@echo off
REM Launches the persistent Search/Scrape browser on CDP port 9223.
REM Keep this window open while the ecosystem runs.
REM Log into LinkedIn in this browser window if prompted.
cd /d "%~dp0"
python -m job_application_agent.launch_browser --role search --headful
pause
