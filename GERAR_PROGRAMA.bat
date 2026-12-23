@echo off
chcp 65001 >nul
title Shiro Boost - Gerar programa
cd /d "%~dp0"
if not exist "app\shiro_app.py" ( echo [ERRO] Falta o arquivo app\shiro_app.py ao lado deste .bat. & pause & exit /b 1 )
if not exist "app\motor.py" ( echo [ERRO] Falta o arquivo app\motor.py. A pasta app precisa ter shiro_app.py e motor.py. & pause & exit /b 1 )
set PY=
where py >nul 2>nul && set PY=py
if not defined PY ( where python >nul 2>nul && set PY=python )
if not defined PY ( echo [ERRO] Python nao encontrado. Instale em python.org e marque "Add python.exe to PATH". & pause & exit /b 1 )
if not exist "shiro_boost.ico" (
  echo Gerando shiro_boost.ico a partir da logo embutida...
  %PY% -c "import sys; sys.path.insert(0,'app'); import motor; open('shiro_boost.ico','wb').write(motor.icon_ico_bytes())"
)
if not exist "shiro_boost.ico" ( echo [ERRO] Nao consegui criar o shiro_boost.ico. & pause & exit /b 1 )
echo === Instalando dependencias ===
%PY% -m pip install --upgrade pip pyinstaller PySide6-Essentials
if errorlevel 1 ( echo [ERRO] pip falhou. Envie o texto acima. & pause & exit /b 1 )
echo === Conferindo o Qt instalado ===
%PY% -c "from PySide6.QtCore import qVersion; print('Qt', qVersion(), 'OK')"
if errorlevel 1 ( echo [ERRO] O PySide6 instalado nao carrega neste Python. Envie o texto acima. & pause & exit /b 1 )
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
echo === Gerando o programa (alguns minutos) ===
%PY% -m PyInstaller --noconfirm --clean --onedir --windowed --uac-admin --icon shiro_boost.ico --name ShiroBoost --collect-all PySide6 --collect-all shiboken6 launcher.py
if errorlevel 1 ( echo [ERRO] PyInstaller falhou. Envie o texto acima. & pause & exit /b 1 )
if not exist "dist\ShiroBoost\_internal\PySide6\Qt6Core.dll" ( echo [ERRO] Qt6Core.dll nao entrou no programa gerado. Envie o texto acima. & pause & exit /b 1 )
if not exist "dist\ShiroBoost\_internal\shiboken6\shiboken6.abi3.dll" if not exist "dist\ShiroBoost\_internal\PySide6\shiboken6.abi3.dll" ( echo [ERRO] shiboken6.abi3.dll nao entrou no programa gerado. Envie o texto acima. & pause & exit /b 1 )
xcopy /E /I /Y app dist\ShiroBoost\app
copy /Y shiro_boost.ico dist\ShiroBoost\shiro_boost.ico >nul
if not exist "dist\ShiroBoost\app\shiro_app.py" ( echo [ERRO] Nao consegui copiar a pasta app. & pause & exit /b 1 )
echo.
echo PRONTO. Programa em: dist\ShiroBoost\ShiroBoost.exe
set ISCC=
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if defined ISCC (
  echo === Gerando o instalador ===
  "%ISCC%" installer.iss
  echo Instalador em: Output\ShiroBoost_Setup.exe
) else (
  echo Para gerar o instalador, instale o Inno Setup 6 e rode este arquivo de novo.
)
pause
