#!/usr/bin/env bash
set -euo pipefail

RAW_URL="${SUNO_CLI_RAW_URL:-https://raw.githubusercontent.com/Ouyang-Yu/suno-cli/main/src/suno_mcp/cli.py}"
INSTALL_DIR="${SUNO_CLI_INSTALL_DIR:-$HOME/.local/bin}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required (Python 3.10+)." >&2
  exit 1
fi

python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || {
  echo "Error: Python 3.10+ is required (found $(python3 --version))." >&2
  exit 1
}

mkdir -p "$INSTALL_DIR"
TARGET="$INSTALL_DIR/suno-mcp"
TMP_FILE="$TARGET.tmp.$$"

echo "Downloading suno-mcp to $TARGET ..."
curl -fsSL "$RAW_URL" -o "$TMP_FILE"
chmod +x "$TMP_FILE"
mv "$TMP_FILE" "$TARGET"
ln -sf "$TARGET" "$INSTALL_DIR/suno-cli"

echo "Installed: $TARGET (and $INSTALL_DIR/suno-cli)"
"$TARGET" --version

case ":$PATH:" in
  *":$INSTALL_DIR:"*) ;;
  *)
    echo ""
    echo "Add $INSTALL_DIR to your PATH if not already configured:"
    echo "  export PATH=\"$INSTALL_DIR:\$PATH\""
    ;;
esac

echo ""
echo "Next: run 'suno-mcp login' once to authorize Suno."
