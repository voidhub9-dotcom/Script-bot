#!/usr/bin/env bash
# Install the public /api/panel route into the existing MCP bridge.
# Execute after bot source deploy. Never replaces .env, keys, or device data.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
bridge="${MCP_MOBILE_HOME:-/home/ubuntu/mcp-mobile}"
target="$bridge/src/http/routes/api/panel.ts"
source="$root/deploy/bridge-panel-route.ts"
if [[ "${1:-}" != "--apply" || "${CONFIRM_IDLE:-}" != "YES" ]]; then
  printf 'DRY RUN. Would install %s -> %s\n' "$source" "$target"
  printf 'To install when ScriptBot is idle:\n  CONFIRM_IDLE=YES bash deploy/install_switch_bridge.sh --apply\n'
  exit 0
fi
if [[ ! -f "$target" ]]; then
  echo "Missing existing panel route: $target. Bridge structure differs; no changes made." >&2
  exit 1
fi
if [[ ! -f "$bridge/package.json" ]]; then
  echo "Missing bridge package.json; no changes made." >&2
  exit 1
fi
backup="$target.backup-$(date -u +%Y%m%dT%H%M%SZ)"
cp -p "$target" "$backup"
restore() {
  echo "Bridge build failed: restoring $backup" >&2
  cp -p "$backup" "$target"
  (cd "$bridge" && npm run build) || true
}
trap restore ERR
cp "$source" "$target"
(cd "$bridge" && npm run build)
trap - ERR
# Stop/start only after a successful build, and only because the operator
# explicitly confirmed there is no in-flight generation.
sudo systemctl restart mcp-bridge.service
sudo systemctl is-active --quiet mcp-bridge.service
printf 'Bridge panel switch route installed; previous version: %s\n' "$backup"
