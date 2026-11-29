#!/usr/bin/env bash
# Source-only install. Explicit operator idle confirmation; no APK/bridge restart.
set -euo pipefail
umask 077
source_dir="$(cd "$(dirname "$0")/.." && pwd)"
production_dir="${SCRIPTBOT_HOME:-/home/ubuntu/scriptbot2}"
check_python="${REVIEW_PYTHON:-$production_dir/.venv/bin/python}"
if [[ "${1:-}" != '--apply' || "${CONFIRM_IDLE:-}" != 'YES' ]]; then
  cat <<EOF
Dry run. Staged source: $source_dir
Production: $production_dir
First inspect REVIEW_REPORT.md, ROLLOUT_AND_ROLLBACK.md and REVIEW_DIFF.patch.
Run a source conflict check:
  python release_ops.py plan --target "$production_dir"
Install dev dependencies in a separate review environment, then while idle:
  REVIEW_PYTHON=/absolute/review-venv/bin/python CONFIRM_IDLE=YES bash deploy/deploy_release.sh --apply
No environment, data, dependencies, APK or bridge files are installed by this script.
EOF
  exit 0
fi
if [[ ! -f "$production_dir/.env" || ! -x "$production_dir/.venv/bin/python" ]]; then
  echo 'Existing .env/.venv required; set SCRIPTBOT_HOME to the actual installation.' >&2
  exit 1
fi
"$check_python" "$source_dir/release_ops.py" plan --target "$production_dir"
(cd "$source_dir" && "$check_python" -m pytest -q tests --timeout=30 -ra)
"$production_dir/.venv/bin/python" -c 'import aiohttp, discord; import asyncio; assert hasattr(asyncio, "timeout"), "Python 3.11+ required"'
backup_dir="${production_dir}_source_backup_$(date -u +%Y%m%dT%H%M%SZ)"
sudo systemctl stop scriptbot.service
"$production_dir/.venv/bin/python" "$source_dir/release_ops.py" apply --target "$production_dir" \
  --backup "$backup_dir" --confirm-service-stopped
(cd "$production_dir" && .venv/bin/python bot.py --check)
sudo systemctl start scriptbot.service
sudo systemctl --no-pager --full status scriptbot.service
echo "Source backup: $backup_dir"
echo 'Follow the live acceptance checklist in ROLLOUT_AND_ROLLBACK.md.'
