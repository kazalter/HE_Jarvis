"""Central authorization policy evaluated before any skill side effect."""

from __future__ import annotations

from loguru import logger

from jarvis.config import SafetySettings
from jarvis.models import SafetyDecision
from jarvis.safety.permissions import RiskLevel


class SafetyGuard:
    """Allow, confirm, or deny operations based on configured risk policy."""

    def __init__(self, settings: SafetySettings) -> None:
        self._settings = settings

    def authorize(self, risk_level: RiskLevel, confirmed: bool = False) -> SafetyDecision:
        if risk_level is RiskLevel.CRITICAL:
            logger.warning("safety risk={} decision=denied", risk_level)
            return SafetyDecision(
                allowed=False,
                risk_level=risk_level,
                message="该操作属于 CRITICAL 风险，默认禁止执行。",
            )

        if risk_level is RiskLevel.HIGH:
            if self._settings.require_confirmation_for_high_risk and not confirmed:
                logger.warning("safety risk={} decision=confirmation_required", risk_level)
                return SafetyDecision(
                    allowed=False,
                    risk_level=risk_level,
                    requires_confirmation=True,
                    message="该操作风险较高，需要二次确认。",
                )
            logger.warning("safety risk={} decision=allowed confirmed={}", risk_level, confirmed)
            return SafetyDecision(allowed=True, risk_level=risk_level)

        if risk_level is RiskLevel.MEDIUM:
            logger.info("safety risk={} decision=allowed", risk_level)
        return SafetyDecision(allowed=True, risk_level=risk_level)
