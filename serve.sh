#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/site"
echo "AP Scheme Hub: http://localhost:8000"
python3 -m http.server 8000
