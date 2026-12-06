"""Alerting hooks (webhook-friendly)."""

from __future__ import annotations

from typing import Callable

from src.core.logger import get_logger

logger = get_logger("monitoring.alerts")


class Alerter:
    def __init__(self, callback: Callable[[str, dict], None] | None = None) -> None:
        self._callback = callback or self._log

    def on_daily_loss_limit(self, message: str, context: dict | None = None) -> None:
        self._callback("daily_loss_limit", {"message": message, **(context or {})})

    def on_drawdown(self, message: str, context: dict | None = None) -> None:
        self._callback("drawdown", {"message": message, **(context or {})})

    def on_reconciliation_mismatch(self, message: str, context: dict | None = None) -> None:
        self._callback("reconciliation_mismatch", {"message": message, **(context or {})})

    @staticmethod
    def _log(kind: str, payload: dict) -> None:
        logger.warning("ALERT %s: %s", kind, payload.get("message"))