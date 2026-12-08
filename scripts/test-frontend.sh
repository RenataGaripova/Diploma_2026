#!/usr/bin/env bash
# Frontend unit tests (Vitest) and the production build.
set -euo pipefail
cd "$(dirname "$0")/../frontend"
[ -d node_modules ] || npm ci --no-audit --no-fund
npx ng test --watch=false
npx ng build
