@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================
echo   [3/4] CSV 가격표를 웹앱 데이터로 반영
echo ============================================
echo.
echo - 입력 파일: rental_models_template.csv
echo - 반영 파일: rental_models.json
echo - 엑셀에서 CSV를 저장한 뒤 이 파일을 더블클릭하세요.
echo.
set "PYCMD=python"
python -c "import sys" >nul 2>nul
if not errorlevel 1 goto HAVEPY
py -3 -c "import sys" >nul 2>nul
if errorlevel 1 goto NOPYTHON
set "PYCMD=py -3"
:HAVEPY
%PYCMD% scripts\sync_csv_to_json.py
if errorlevel 1 goto SYNCFAIL
echo.
echo [완료] CSV 내용을 rental_models.json 에 반영했습니다.
echo 브라우저에서 F5 로 새로고침하면 새 가격이 보입니다.
echo.
pause
exit /b 0

:SYNCFAIL
echo.
echo [오류] 반영에 실패했습니다. 위에 표시된 오류 내용을 확인하세요.
echo CSV의 열 이름과 숫자 칸을 확인한 뒤 다시 시도하세요.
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
