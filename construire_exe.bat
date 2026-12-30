@echo off
chcp 65001 >nul
setlocal
REM ============================================================
REM  Fly Around the World : construction de l'exe (PyInstaller)
REM  A lancer depuis ce dossier (celui qui contient run.py).
REM  Resultat : dist\FlyAroundTheWorld\FlyAroundTheWorld.exe
REM  Partie et fiches avions : %APPDATA%\FlyAroundTheWorld
REM ============================================================
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python est introuvable. Installer Python 3.10 ou plus recent, puis relancer.
  pause
  exit /b 1
)

echo.
echo [1/4] Environnement Python propre (build\venv) : seules les dependances de l'appli...
if exist "build\venv" rmdir /s /q "build\venv"
python -m venv "build\venv"
if errorlevel 1 goto :erreur
set "PY=%~dp0build\venv\Scripts\python.exe"
"%PY%" -m pip install --upgrade pip >nul
"%PY%" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :erreur

echo.
echo [2/4] Construction de l'exe...
"%PY%" tools\preparer_web_exe.py "build\web_exe"
if errorlevel 1 goto :erreur
if exist "dist\FlyAroundTheWorld" rmdir /s /q "dist\FlyAroundTheWorld"
"%PY%" -m PyInstaller --noconfirm --clean --console ^
  --name FlyAroundTheWorld ^
  --icon "%~dp0web\img\icone.ico" ^
  --distpath dist --workpath build\pyinstaller --specpath build ^
  --add-data "%~dp0build\web_exe;web" ^
  --add-data "%~dp0data;data" ^
  --collect-all SimConnect ^
  --collect-submodules uvicorn ^
  --collect-submodules websockets ^
  --hidden-import app.sim.simconnect_backend ^
  --hidden-import app.sim.mock_backend ^
  run.py
if errorlevel 1 goto :erreur

echo.
echo [3/4] Partie en cours...
set "CIBLE=%APPDATA%\FlyAroundTheWorld\saves"
if exist "%CIBLE%\campagne.json" (
  echo Une partie existe deja dans %CIBLE% : elle est conservee.
) else (
  if exist "saves\campagne.json" (
    choice /c ON /m "Copier la partie de ce dossier (saves) vers l'exe ? O = oui, N = non"
    if not errorlevel 2 (
      xcopy "saves" "%CIBLE%\" /e /i /y >nul
      echo Partie copiee dans %CIBLE%.
    )
  ) else (
    echo Aucune partie a copier : une nouvelle campagne sera proposee au lancement.
  )
)

echo.
echo Zip de distribution (a joindre a la release GitHub)...
for /f "usebackq delims=" %%v in (`call "%PY%" -c "from app.config import VERSION; print(VERSION)"`) do set "VERSION=%%v"
if exist "dist\FlyAroundTheWorld-%VERSION%.zip" del "dist\FlyAroundTheWorld-%VERSION%.zip"
"%PY%" -c "import shutil; shutil.make_archive(r'dist\FlyAroundTheWorld-%VERSION%', 'zip', 'dist', 'FlyAroundTheWorld')"
echo   Zip : %~dp0dist\FlyAroundTheWorld-%VERSION%.zip

echo.
echo [4/4] Termine.
echo   Exe     : %~dp0dist\FlyAroundTheWorld\FlyAroundTheWorld.exe
echo   Partie  : %APPDATA%\FlyAroundTheWorld\saves
echo   Pour distribuer : zipper tout le dossier dist\FlyAroundTheWorld (pas l'exe seul).
echo.
pause
exit /b 0

:erreur
echo.
echo La construction a echoue : voir les messages ci-dessus.
pause
exit /b 1
