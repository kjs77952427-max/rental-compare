@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================
echo   [4/4] 블로그 비교표 카드 만들기
echo ============================================
echo.
echo - 입력 파일: rental_models.json
echo - 첫 번째 모델로 기본 비교표를 만듭니다.
echo - 다른 모델을 지정하려면 README의 실행 예시를 참고하세요.
echo.
set "PYCMD=python"
python -c "import sys" >nul 2>nul
if not errorlevel 1 goto HAVEPY
py -3 -c "import sys" >nul 2>nul
if errorlevel 1 goto NOPYTHON
set "PYCMD=py -3"
:HAVEPY
%PYCMD% -c "import PIL" >nul 2>nul
if errorlevel 1 goto NOPILLOW
%PYCMD% scripts\blog_precalc_and_card.py
if errorlevel 1 goto CARDFAIL
echo.
echo [완료] 비교표 이미지와 블로그 글 데이터를 만들었습니다.
echo 결과는 이 폴더 안의 output 폴더에 날짜_모델_템플릿 이름으로 저장됩니다.
echo - card 로 시작하는 png 파일: 블로그에 넣을 비교표 이미지
echo - post_payload.json 파일: 블로그 글 초안 데이터
echo.
echo output 폴더를 엽니다...
start "" explorer "%~dp0output"
echo.
pause
exit /b 0

:NOPILLOW
echo [안내] Pillow 패키지가 아직 설치되지 않았습니다.
echo 먼저 1_패키지_설치.bat 를 더블클릭해 주세요.
echo.
pause
exit /b 1

:CARDFAIL
echo.
echo [오류] 카드 생성에 실패했습니다. 위에 표시된 오류 내용을 확인하세요.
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
