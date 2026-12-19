@echo off
chcp 65001 >nul
title Studio rolek
cd /d "%~dp0"
set "PY=%USERPROFILE%\silnik-rolek\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
rem Aktualizacja z GitHuba (silnik + studio), gdy Studio jest w repozytorium i jest git
where git >nul 2>nul && if exist "..\.git" (
  echo Sprawdzam aktualizacje...
  git -C .. diff --quiet || git -C .. -c user.name="Studio rolek" -c user.email=studio@localhost commit -qam "Zmiany ze Studia (lekcje, marka)"
  git -C .. -c user.name="Studio rolek" -c user.email=studio@localhost pull --rebase --autostash --quiet || (git -C .. rebase --abort >nul 2>nul & echo Aktualizacja sie nie udala, uruchamiam obecna wersje.)
)
set "FLAGA="
:start
echo Uruchamiam Studio rolek...  (zamknij to okno, zeby wylaczyc)
"%PY%" studio.py %FLAGA%
rem kod 3 = Studio zaktualizowalo sie przyciskiem i prosi o restart
if %ERRORLEVEL%==3 (set "FLAGA=--bez-przegladarki" & goto start)
pause
