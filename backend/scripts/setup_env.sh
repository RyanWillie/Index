#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV_DIR="$BACKEND_DIR/.venv"
PYTHON_BIN="$VENV_DIR/bin/python"

if ! command -v uv >/dev/null 2>&1; then
  echo "Error: uv is required but not installed." >&2
  echo "Install uv: https://docs.astral.sh/uv/getting-started/installation/" >&2
  exit 1
fi

cd "$BACKEND_DIR"

if [ ! -x "$PYTHON_BIN" ]; then
  echo "Creating virtual environment at $VENV_DIR"
  uv venv "$VENV_DIR"
fi

# Ensure pip exists inside the virtualenv for environments created without pip.
"$PYTHON_BIN" -m ensurepip --upgrade >/dev/null 2>&1 || true

if [ "${SKIP_PY_DEPS_INSTALL:-0}" != "1" ]; then
  echo "Installing backend dependencies"
  uv pip install --python "$PYTHON_BIN" -r "$BACKEND_DIR/requirements.txt"
else
  echo "Skipping dependency installation (SKIP_PY_DEPS_INSTALL=1)"
fi

if [ ! -f "$BACKEND_DIR/.env" ] && [ -f "$BACKEND_DIR/.env.example" ]; then
  cp "$BACKEND_DIR/.env.example" "$BACKEND_DIR/.env"
  echo "Created backend/.env from backend/.env.example"
fi

echo "Verifying critical backend imports"
"$PYTHON_BIN" - <<'PY'
import importlib
import sys

required = [
    "fastapi",
    "pydantic_settings",
    "mcp",
    "mcp.server.fastmcp",
]

missing = []
for module_name in required:
    try:
        importlib.import_module(module_name)
    except Exception as exc:
        missing.append((module_name, str(exc)))

if missing:
    for module_name, err in missing:
        print(f"Missing module: {module_name} ({err})", file=sys.stderr)
    raise SystemExit(1)

print("Environment ready: FastAPI + MCP/FastMCP imports are available.")
PY

echo "Backend environment setup complete."
echo "Activate with: source $VENV_DIR/bin/activate"
