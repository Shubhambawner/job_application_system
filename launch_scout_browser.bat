@echo off
REM Launches the dedicated Recruiter Scout browser on CDP port 9224.
REM Used exclusively by job_enrichment_system for Google recruiter searches.
cd /d "%~dp0"
python -m job_application_agent.launch_browser --role scout --headful
pause
