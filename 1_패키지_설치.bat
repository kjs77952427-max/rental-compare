@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================
echo   [1/4] 파이썬 패키지 설치 - Pillow
echo ============================================
echo.
set "PYCMD=python"
python -c "import sys" >nul 2>nul
if not errorlevel 1 goto HAVEPY
py -3 -c "import sys" >nul 2>nul
if errorlevel 1 goto NOPYTHON
set "PYCMD=py -3"
:HAVEPY
echo 사용할 파이썬:
%PYCMD% --version
echo.
echo pip install pillow 실행 중...
echo.
%PYCMD% -m pip install --upgrade pillow
if errorlevel 1 goto PIPFAIL
echo.
echo [완료] Pillow 설치가 끝났습니다.
echo 이제 4_블로그_카드_생성.bat 를 사용할 수 있습니다.
echo.
pause
exit /b 0

:PIPFAIL
echo.
echo [오류] Pillow 설치에 실패했습니다.
echo 인터넷 연결을 확인한 뒤 이 파일을 다시 더블클릭하세요.
echo.
pause
exit /b 1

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
