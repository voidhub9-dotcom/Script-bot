"""Conservative, opt-in quality routing for configured model endpoints.

Tracks structural/transport outcomes, *not* actual Roblox feature success.
Never discovers providers or authorizes spending. No prompts or API keys stored.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from pathlib import Path


class ModelQualityRouter:
    def __init__(self, path: str | Path, enabled: bool = True):
        self.path = Path(path)
        self.enabled = enabled
        self._lock = threading.RLock()

    def _read(self) -> dict:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(value, dict) and value.get("schema") == 1 and isinstance(value.get("models"), dict):
                return value
        except (OSError, ValueError, TypeError):
            pass
        return {"schema": 1, "models": {}}

    @staticmethod
    def _identity(client) -> str:
        # Distinguish different models sharing the same provider name.
        return f"{getattr(client, 'name', 'model')}|{getattr(client, 'model', '')}"

    def ordered_indices(self, clients: list, role: str, offset: int = 0) -> list[int]:
        if not clients:
            return []
        # Respect explicitly configured priority until enough direct experience exists.
        order = list(range(len(clients)))
        if not self.enabled or len(order) < 2:
            return order[offset:] + order[:offset]
        with self._lock:
            models = self._read()["models"]
        role = "repair" if role == "repair" else "generate"

        def rank(i):
            row = models.get(self._identity(clients[i]), {})
            stats = row.get(role, {}) if isinstance(row, dict) else {}
            n = stats.get("requests", 0)
            ok = stats.get("accepted", 0)
            # Do not displace the primary on an insignificant sample.
            # Smoothed quality only after at least 5 outcomes.
            quality = (ok + 2) / (n + 4) if isinstance(n, int) and n >= 5 and isinstance(ok, int) else None
            # Dedicated repair model is the default only for the repair role;
            # measured quality can outrank it after enough evidence exists.
            is_repair_model = str(getattr(clients[i], "name", "")).startswith("openrouter-repair:")
            baseline = (0.54 if is_repair_model and role == "repair" else 0.5)
            return (-(quality if quality is not None else baseline), i)
        order.sort(key=rank)
        return order[offset:] + order[:offset]

    def record(self, client, role: str, outcome: str, duration: float) -> None:
        if not self.enabled:
            return
        role = "repair" if role == "repair" else "generate"
        if outcome not in {"accepted", "contract", "timeout", "rate_limited", "unavailable", "error"}:
            return
        duration = float(duration)
        if not math.isfinite(duration) or duration < 0:
            duration = 0
        with self._lock:
            data = self._read()
            item = data["models"].setdefault(self._identity(client), {})
            row = item.setdefault(role, {"requests": 0, "accepted": 0, "contract": 0,
                                         "timeout": 0, "rate_limited": 0,
                                         "unavailable": 0, "error": 0, "seconds_total": 0.0})
            row["requests"] += 1
            row[outcome] += 1
            row["seconds_total"] = round(float(row.get("seconds_total", 0)) + min(duration, 7200), 2)
            item["last_seen"] = int(time.time())
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + f".{os.getpid()}.{threading.get_ident()}.tmp")
            try:
                with tmp.open("w", encoding="utf-8") as f:
                    json.dump(data, f, sort_keys=True, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, self.path)
            finally:
                tmp.unlink(missing_ok=True)

    def summary(self) -> dict:
        with self._lock:
            return self._read()["models"]
