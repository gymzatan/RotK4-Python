@echo off
rem Double-click to play.  The first time, drop your own GBA file on this file.
setlocal
set "PY="
for /f "usebackq delims=" %%A in (`py -3 -c "import sys; print(sys.version_info >= (3, 11))" 2^>^&1`) do if "%%A"=="True" set "PY=py -3"
if not defined PY for /f "usebackq delims=" %%A in (`python -c "import sys; print(sys.version_info >= (3, 11))" 2^>^&1`) do if "%%A"=="True" set "PY=python"
if not defined PY (
    for /f "delims=" %%A in ('chcp 65001') do rem
    type "%~dp0game\texts\no_python.txt"
    pause
    exit /b 2
)
%PY% "%~dp0play.py" %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" pause
exit /b %CODE%
