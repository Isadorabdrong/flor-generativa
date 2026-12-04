@echo off
rem Flor Generativa - inicia o programa no Windows (duplo clique neste arquivo).
rem Na primeira vez cria o ambiente .venv e instala as dependencias.
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto executar

echo Preparando o ambiente pela primeira vez...
py -3 -m venv .venv 2>nul
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if not exist ".venv\Scripts\python.exe" goto sem_python
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto erro

:executar
".venv\Scripts\python.exe" main.py
if errorlevel 1 goto erro
goto fim

:sem_python
echo.
echo Python nao encontrado. Instale o Python 3.10 a 3.13 em https://www.python.org/downloads/
echo e marque a opcao "Add python.exe to PATH" durante a instalacao.
pause
goto fim

:erro
echo.
echo Algo deu errado. Veja a mensagem acima.
pause

:fim
