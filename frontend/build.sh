#!/usr/bin/env bash
# Build the 3D frontend bundle into ../site/assets/office.js
set -euo pipefail
cd "$(dirname "$0")"
npm ci
npx esbuild src/main.js --bundle --minify --format=esm --target=safari15,es2020 --outfile=../site/assets/office.js
echo "Built ../site/assets/office.js - remember to bump office.js?v=N in ../site/index.html"
