import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import lead_strategy  # noqa: E402
import router  # noqa: E402
from session_manager import SessionState  # noqa: E402


def _session() -> SessionState:
    return SessionState("test-signal-session")


def test_business_signal_low_returns_none():
    s = _session()
    strategy = lead_strategy.decide_lead_strategy_with_signal(
        s, router.INTENT_BUSINESS_INQUIRY, 0.30
    )
    assert strategy is None


def test_business_signal_mid_returns_soft():
    s = _session()
    strategy = lead_strategy.decide_lead_strategy_with_signal(
        s, router.INTENT_BUSINESS_INQUIRY, 0.60
    )
    assert strategy == lead_strategy.LEAD_SOFT


def test_business_signal_high_returns_strong():
    s = _session()
    strategy = lead_strategy.decide_lead_strategy_with_signal(
        s, router.INTENT_BUSINESS_INQUIRY, 0.85
    )
    assert strategy == lead_strategy.LEAD_STRONG
