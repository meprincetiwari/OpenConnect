#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

echo "===== AUTOMATED TESTS ====="
python -m pytest -q

echo "===== PYTHON VALIDATION ====="
python -m compileall -q app database services deployment

echo "===== NODE VALIDATION ====="
node --check bridges/whatsapp/production.js

echo "===== DEPENDENCY VALIDATION ====="
python -m pip check

echo "===== FILESYSTEM SECURITY ====="
python deployment/security_check.py

echo "===== SECRET SCANNING ====="
gitleaks git . --redact=100 --no-banner

echo "===== GIT VALIDATION ====="
git diff --check

echo "================================"
echo "LOCAL VALIDATION PASSED"
echo "================================"
