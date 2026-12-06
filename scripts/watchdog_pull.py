#!/usr/bin/env python3
"""Watchdog 전환 기준일 기반 Pull/Local 하트비트 조회 모듈"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

PUBLIC_STATUS_API = (
    "https://api.github.com/repos/gimpo-rebuilding/magazine/contents/status/publish/{slot}.json"
)
PUBLIC_STATUS_CUTOFF_SLOT = os.environ.get("PUBLIC_STATUS_CUTOFF_SLOT", "2026-12-07T08")


def fetch_public_publish_status(slot: str, retries: int = 3) -> dict | None:
    url = PUBLIC_STATUS_API.format(slot=slot)
    headers = {
        "Accept": "application/vnd.github.raw+json",
        "User-Agent": "gimpo-ops-watchdog/1.0",
    }
    for attempt in range(1, retries + 1):
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data if isinstance(data, dict) else {}
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if attempt == retries:
                raise RuntimeError(f"GitHub API HTTP {exc.code} for {slot}") from exc
            time.sleep(3 * attempt)
        except urllib.error.URLError as exc:
            if attempt == retries:
                raise RuntimeError(f"Network error for {slot}: {exc}") from exc
            time.sleep(3 * attempt)
        except json.JSONDecodeError:
            return {}
    return None


def load_heartbeat_with_cutoff(
    kind: str,
    slot: str,
    local_loader: Callable[[Path], dict | None],
    public_fetcher: Callable[[str], dict | None] = fetch_public_publish_status,
    cutoff: str = PUBLIC_STATUS_CUTOFF_SLOT,
) -> dict | None:
    if kind == "publish" and slot >= cutoff:
        return public_fetcher(slot)
    return local_loader(Path("heartbeats") / kind / f"{slot}.json")
