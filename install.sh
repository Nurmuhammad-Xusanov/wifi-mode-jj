#!/usr/bin/env bash
# install.sh — build helpers and symlink wifi-mode-jj into ~/.local/bin.
set -euo pipefail

SRC="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
BIN="${HOME}/.local/bin"

mkdir -p "$BIN"
chmod +x "$SRC/wifi-mode-jj" "$SRC/lib/radar.py" 2>/dev/null || true
ln -sfn "$SRC/wifi-mode-jj" "$BIN/wifi-mode-jj"

# beacon injector: needs gcc + libpcap headers (pacman -S gcc libpcap)
if [[ -f $SRC/lib/beacon_inject.c ]]; then
  if command -v gcc >/dev/null 2>&1 && gcc -O2 -o "$SRC/lib/beacon_inject" \
       "$SRC/lib/beacon_inject.c" -lpcap 2>/dev/null; then
    echo "built: $SRC/lib/beacon_inject"
  else
    echo "note  could not build lib/beacon_inject (need gcc + libpcap headers)"
  fi
fi

echo "installed:"
ls -l "$BIN/wifi-mode-jj"

case ":$PATH:" in
  *":$BIN:"*) echo "ok  $BIN is on PATH — run: wifi-mode-jj status" ;;
  *)          echo "note  add to PATH:  export PATH=\"$BIN:\$PATH\"" ;;
esac
