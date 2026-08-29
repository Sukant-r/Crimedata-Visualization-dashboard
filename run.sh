#!/usr/bin/env bash
# One-command setup + launch for the Crime Data Visualization Platform.
set -e

cd "$(dirname "$0")"

if [ ! -d "venv" ]; then
  echo "Creating virtual environment..."
  python3 -m venv venv
fi

source venv/bin/activate

echo "Installing dependencies..."
pip install -q --upgrade pip
pip install -q -r requirements.txt

echo "Starting Crime Data Visualization Platform on http://127.0.0.1:5000 ..."
python app.py
