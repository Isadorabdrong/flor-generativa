#!/usr/bin/env bash
# Flor Generativa — inicia o programa no macOS ou Linux.
# Na primeira vez cria o ambiente .venv e instala as dependências.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "Preparando o ambiente pela primeira vez..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python main.py
