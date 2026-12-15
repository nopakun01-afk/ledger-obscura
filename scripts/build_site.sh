#!/usr/bin/env bash
# Cloudflare Pages build: copy ONLY public files into _site/ (Build output directory = _site).
# Anything not listed here (scanner.py, history/, .github/, docs) is NOT published.
# Adding a new public page/file? Add it to PUBLIC below (see ARCHITECTURE.md section 5).
set -euo pipefail
PUBLIC=(index.html data.json config.json watchlist.txt _redirects)
PUBLIC_DIRS=(assets shared)

rm -rf _site
mkdir -p _site
for f in "${PUBLIC[@]}"; do
  if [ ! -f "$f" ]; then echo "ERROR: missing public file $f" >&2; exit 1; fi
  cp "$f" _site/
done
for d in "${PUBLIC_DIRS[@]}"; do
  if [ -d "$d" ]; then cp -r "$d" _site/; fi
done
echo "Built _site:"
ls -la _site
