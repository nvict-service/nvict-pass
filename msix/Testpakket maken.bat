@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0sign-test.ps1"
echo.
echo Het testpakket staat in Output\storetest. Dubbelklik daar op Installeren.bat.
pause
