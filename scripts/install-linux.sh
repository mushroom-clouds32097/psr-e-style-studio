#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_BIN="$APP_DIR/PSR-E Style Studio"
ICON_SRC="$APP_DIR/app_icon.png"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/512x512/apps"
MIME_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/mime/packages"
DESKTOP_FILE="$DESKTOP_DIR/psr-e-style-studio.desktop"
ICON_FILE="$ICON_DIR/psr-e-style-studio.png"
MIME_FILE="$MIME_DIR/psr-e-style-studio.xml"

if [[ "${1:-}" == "--uninstall" ]]; then
  rm -f "$DESKTOP_FILE" "$ICON_FILE" "$MIME_FILE"
  command -v update-mime-database >/dev/null 2>&1 && update-mime-database "${XDG_DATA_HOME:-$HOME/.local/share}/mime" || true
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DESKTOP_DIR" || true
  echo "Removed PSR-E Style Studio desktop launcher and .sty association."
  exit 0
fi

if [[ ! -x "$APP_BIN" ]]; then
  echo "Error: executable not found at $APP_BIN" >&2
  exit 1
fi

mkdir -p "$DESKTOP_DIR" "$ICON_DIR" "$MIME_DIR"

if [[ -f "$ICON_SRC" ]]; then
  cp "$ICON_SRC" "$ICON_FILE"
fi

cat > "$MIME_FILE" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">
  <mime-type type="application/x-yamaha-style">
    <comment>Yamaha Keyboard Style</comment>
    <glob pattern="*.sty"/>
    <glob pattern="*.prs"/>
    <glob pattern="*.pst"/>
    <glob pattern="*.sst"/>
    <glob pattern="*.bcs"/>
    <glob pattern="*.fps"/>
  </mime-type>
</mime-info>
XML

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=PSR-E Style Studio
Comment=Compose, convert, and preview Yamaha PSR-E SFF1/SFF2 styles
Exec="$APP_BIN" %f
Icon=psr-e-style-studio
Terminal=false
Categories=AudioVideo;Audio;Music;Midi;
MimeType=application/x-yamaha-style;
StartupNotify=true
EOF

chmod +x "$DESKTOP_FILE"
command -v update-mime-database >/dev/null 2>&1 && update-mime-database "${XDG_DATA_HOME:-$HOME/.local/share}/mime" || true
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DESKTOP_DIR" || true

echo "Installed PSR-E Style Studio desktop entry and .sty Open With association."
echo "Keep this folder in place: $APP_DIR"
echo "To remove later, run: \"$APP_DIR/install-desktop.sh\" --uninstall"
