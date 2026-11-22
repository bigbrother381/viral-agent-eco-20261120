@echo off
rem ATELIER (prototype A3) : refait la vidéo « Le Roi du Miroir » puis la contrôle. Aucun réseau, aucun fichier du moteur touché.
set PY=C:\Users\FATEN\AppData\Local\Python\pythoncore-3.15-64\python.exe
cd /d "%~dp0"
echo === Rendu (environ 30 secondes) ===
"%PY%" -X utf8 chat_lion_miroir.py
if errorlevel 1 goto erreur
echo === Controle de la video ===
"%PY%" -X utf8 controle_video.py
if errorlevel 1 goto erreur
echo.
echo Video : %~dp0sorties\chat-lion-miroir.mp4
echo Images de controle : %~dp0sorties\controle\
pause
exit /b 0
:erreur
echo.
echo Une etape a echoue : voir le message ci-dessus.
pause
exit /b 1
