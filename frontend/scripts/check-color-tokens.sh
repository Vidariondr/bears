#!/usr/bin/env bash
# Components use only the named color tokens from src/index.css (surface, raised, fg, muted,
# line, accent, danger, warning, success). Raw Tailwind palette classes and `dark:` variants
# bypass the theme: they don't follow the System/Light/Dark choice.
set -uo pipefail
cd "$(dirname "$0")/../src"
fail=0

if grep -rnE '\bdark:[a-z[!]' --include='*.ts' --include='*.tsx' . ; then
  echo "check-color-tokens: use a color token instead of a dark: variant"
  fail=1
fi

palette='red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose|slate|gray|zinc|neutral|stone|white|black'
if grep -rnE "\b(bg|text|border|divide|ring|outline|fill|stroke|from|via|to|shadow|decoration|caret|placeholder)-($palette)(-[0-9]+)?\b" \
    --include='*.ts' --include='*.tsx' . ; then
  echo "check-color-tokens: use a color token (bg-surface, text-danger, …) instead of a raw palette class"
  fail=1
fi

exit $fail
