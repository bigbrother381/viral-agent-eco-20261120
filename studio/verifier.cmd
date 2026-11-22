@echo off
rem STUDIO A3b-1 : lance les tests et les mutations. Aucun reseau, aucun fichier du moteur touche.
set PY=C:\Users\FATEN\AppData\Local\Python\pythoncore-3.15-64\python.exe
cd /d "%~dp0"
echo === Tests A3b-1 ===
"%PY%" -X utf8 -B test_a3b1.py
if errorlevel 1 goto erreur
echo === Mutations (le temoin doit etre OK, puis toutes DETECTEES) ===
"%PY%" -X utf8 -B mutations_a3b1.py
if errorlevel 1 goto erreur
echo.
echo TOUT EST VERT.
pause
exit /b 0
:erreur
echo.
echo Une etape a echoue : prends une photo de cet ecran pour Terminator.
pause
exit /b 1
