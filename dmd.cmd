@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONPATH="
set "PYTHONHOME="
set "PYTHONNOUSERSITE=1"
set "VENV=%CD%\.venv\Scripts"
set "PY=%VENV%\python.exe"
if not "%~1"=="" if /i not "%~1"=="run" if /i not "%~1"=="build" if /i not "%~1"=="test" if /i not "%~1"=="setup" (
  echo Usage: dmd.cmd [run^|setup^|build^|test]
  exit /b 2
)
if exist "%PY%" goto ready
if exist ".venv" goto missing
py -3.12 -c "import venv, ensurepip" >nul 2>&1
if errorlevel 1 goto fallback
py -3.12 -m venv .venv || goto missing
goto ready
:fallback
python -c "import sys, venv, ensurepip; sys.exit(sys.version_info[:2] != (3,12))" || goto missing
python -m venv .venv || goto missing
:ready
"%PY%" -c "import sys; sys.exit(sys.prefix == sys.base_prefix or sys.version_info[:2] != (3,12) or sys.maxsize < 2**32)" || goto missing
set "PATH=%VENV%;%PATH%"
if /i "%~1"=="build" goto tools
if /i "%~1"=="test" goto tools
"%PY%" -c "import PySide6; import sys; sys.exit(PySide6.__version__ != '6.11.2')" >nul 2>&1
if errorlevel 1 (
  "%PY%" -m pip install "PySide6==6.11.2" || goto failed
)
if /i "%~1"=="setup" goto check
"%PY%" main.py
if errorlevel 1 goto failed
exit /b 0
:check
"%PY%" -m pip check || goto failed
exit /b 0
:tools
"%PY%" -m pip install -r packaging\requirements-build.txt || goto failed
"%PY%" -m pip check || goto failed
if /i "%~1"=="test" goto tests
"%PY%" scripts\build_windows.py || goto failed
exit /b 0
:tests
set "PYTHONPATH=%CD%\src;%CD%"
set "QT_QPA_PLATFORM=windows"
"%PY%" -m pytest tests/test_beta_0_2_5_release_metadata.py tests/test_m12_native_project_model.py tests/test_m13_6_windows_packaging.py -q -p no:cacheprovider || goto failed
exit /b 0
:missing
echo Install full 64-bit Python 3.12 with pip and venv. Check README.md if .venv already exists.
:failed
echo DMD could not finish. Review the error above and README.md.
if "%~1"=="" pause
exit /b 1
