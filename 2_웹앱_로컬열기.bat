@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================
echo   [2/4] 정수기 비교 웹앱 - 로컬 서버 열기
echo ============================================
echo.
set "PYCMD=python"
python -c "import sys" >nul 2>nul
if not errorlevel 1 goto HAVEPY
py -3 -c "import sys" >nul 2>nul
if errorlevel 1 goto NOPYTHON
set "PYCMD=py -3"
:HAVEPY
echo 브라우저 주소: http://localhost:8000
echo.
echo - 이 검은 창이 서버입니다. 창을 닫으면 웹앱이 꺼집니다.
echo - 종료할 때는 이 창에서 Ctrl+C 를 누르거나 창을 닫으세요.
echo - 이미 8000 포트를 쓰는 창이 있으면 먼저 닫아 주세요.
echo.
start "" "http://localhost:8000"
%PYCMD% -m http.server 8000
echo.
echo [안내] 서버가 종료되었습니다.
pause
exit /b 0

:NOPYTHON
echo [안내] 이 PC에서 파이썬을 찾을 수 없습니다.
echo.
echo PowerShell 창을 열고 아래 명령을 입력하면 파이썬을 설치할 수 있습니다.
echo     winget install Python.Python.3.12
echo.
echo 설치가 끝나면 이 창을 닫고 이 파일을 다시 더블클릭하세요.
echo 설치 화면에서 Add python.exe to PATH 를 꼭 체크하세요.
echo.
pause
exit /b 1
