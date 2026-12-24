@echo off
setlocal
title CloudPilot 0.6.0 - Windows
cd /d "%~dp0" || exit /b 1
set "AWS_PAGER="
set "PY=.venv\Scripts\python.exe"
if not exist "cloudpilot.py" goto extract
if not exist "CloudPilot.html" goto extract
:menu
echo.
echo   CloudPilot   /   Mumbai   /   ap-south-1
echo   1   Set up or repair Python packages
echo   2   AWS browser sign-in or renewal
echo   3   Read only
echo   4   Live control
echo   5   Offline demo
echo   6   AWS logout
echo   7   Exit
choice /c 1234567 /n /m "Choose 1-7: "
if errorlevel 7 exit /b
if errorlevel 6 goto logout
if errorlevel 5 goto demo
if errorlevel 4 goto control
if errorlevel 3 goto read
if errorlevel 2 goto login
if errorlevel 1 goto install
exit /b
:install
where aws.exe >nul 2>&1 || echo Install AWS CLI v2 and reopen this launcher before login.
if exist "%PY%" goto packages
py -3 -c "import sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if errorlevel 1 goto python
py -3 -m venv .venv
if errorlevel 1 goto failed
goto packages
:python
python -c "import sys;sys.exit(sys.version_info < (3,10))" || goto missing
python -m venv .venv || goto failed
:packages
"%PY%" -m pip install --upgrade "boto3[crt]>=1.42,<2" || goto failed
"%PY%" -m pip check || goto failed
"%PY%" -c "import boto3,awscrt;print('Ready. Boto3',boto3.__version__)" || goto failed
goto menu
:login
echo Use your own AWS identity. If asked for region, enter ap-south-1.
aws.exe login --profile cloudpilot --region ap-south-1 || goto failed
goto menu
:read
"%PY%" -B cloudpilot.py --profile cloudpilot --region ap-south-1
goto done
:control
echo Live changes can interrupt work or incur charges. Check the account in the dashboard.
choice /c YN /n /m "Enable live controls for this session? [Y/N] "
if errorlevel 2 goto menu
if not errorlevel 1 goto menu
"%PY%" -B cloudpilot.py --profile cloudpilot --region ap-south-1 --control
:done
if errorlevel 1 goto failed
goto menu
:demo
start "" "%~dp0CloudPilot.html"
goto menu
:logout
aws.exe logout --profile cloudpilot || goto failed
goto menu
:failed
echo Check the error above. Run setup first, then sign in. Do not share login links or codes.
goto menu
:missing
echo Install Python 3.12 or newer from python.org and reopen this file.
pause
exit /b 1
:extract
echo Extract the complete ZIP before running this launcher.
pause
exit /b 1
