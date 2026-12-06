"""Configuration loading and deep-merge helpers.

All YAML files in ``config/`` are merged into a single nested dict. Market
configs (btc/eurusd/gold) are accessible through ``cfg["universe"][market]``
as well as their top-level section (``market``/``data``).
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_config(config_dir: str | Path | None = None) -> dict[str, Any]:
    """Load and merge every ``*.yaml`` file in the config directory.

    Per-market files (btc/eurusd/gold) carry a ``market`` section with a
    ``key`` and are namespaced under ``markets[key]`` instead of leaking their
    keys to the top level, so ``execution.yaml``/``risk.yaml`` are unaffected.
    """
    directory = Path(config_dir) if config_dir else CONFIG_DIR
    merged: dict[str, Any] = {"markets": {}}
    market_names = {"btc", "eurusd", "gold"}
    for path in sorted(directory.glob("*.yaml")):
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        market_section = data.get("market") if isinstance(data, dict) else None
        if market_section and market_section.get("key") in market_names:
            key = market_section["key"]
            merged["markets"][key] = {
                "market": copy.deepcopy(market_section),
                "data": copy.deepcopy(data.get("data", {})),
            }
        else:
            merged = _deep_merge(merged, data)
    return merged


def get_market_config(cfg: dict[str, Any], market_key: str | None = None) -> dict[str, Any]:
    """Return the resolved config for a market (defaults to active_market).

    Universe metadata from ``global.yaml`` is merged with the per-market
    ``market``/``data`` sections; the per-market file wins on conflicts.
    """
    key = market_key or cfg.get("active_market", "btc")
    universe = cfg.get("universe", {})
    if key not in universe:
        raise KeyError(f"unknown market '{key}'; known: {sorted(universe)}")
    resolved = copy.deepcopy(universe[key])
    per_market = cfg.get("markets", {}).get(key, {})
    resolved.update(copy.deepcopy(per_market.get("market", {})))
    resolved["data"] = copy.deepcopy(per_market.get("data", {}))
    resolved["key"] = resolved.get("key", key)
    return resolved


def project_path(cfg: dict[str, Any], name: str) -> Path:
    """Resolve a configured relative path against the project root."""
    rel = cfg.get("paths", {}).get(name, name)
    return PROJECT_ROOT / rel
