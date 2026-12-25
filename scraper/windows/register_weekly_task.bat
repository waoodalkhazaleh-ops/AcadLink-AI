@echo off
REM ============================================================
REM  Registers a Windows Task Scheduler job: every Sunday 10:00
REM  runs run_scraper_windows.bat. The scraper itself decides what is due
REM  (schedule/calendar/announcements weekly, the rest once per semester).
REM ============================================================
chcp 65001 >nul
set TASK=AcadLink-AI Scraper
set SCRIPT=%~dp0run_scraper_windows.bat

schtasks /Create /F /TN "%TASK%" /TR "\"%SCRIPT%\"" /SC WEEKLY /D SUN /ST 10:00
if %ERRORLEVEL%==0 (
    echo Task "%TASK%" registered. To test now:  schtasks /Run /TN "%TASK%"
    echo To remove it:  schtasks /Delete /TN "%TASK%" /F
) else (
    echo Failed to register the task. Try running this file as Administrator.
)
pause
