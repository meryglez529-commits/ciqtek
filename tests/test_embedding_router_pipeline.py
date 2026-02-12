import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import router  # noqa: E402


def test_hard_rule_competitor_intercept():
    result = router.route_by_hard_rules("请对比蔡司和你们的方案")
    assert result is not None
    assert result.intent == router.INTENT_COMPETITOR
    assert result.confidence == "rule"


def test_embedding_match_business_inquiry():
    result = router.route_by_embedding("我想购买你们的设备，先给个报价")
    assert result is not None
    assert result.intent == router.INTENT_BUSINESS_INQUIRY
    assert result.confidence == "embedding"


def test_embedding_match_product_param():
    result = router.route_by_embedding("SEM3200分辨率是多少")
    assert result is not None
    assert result.intent == router.INTENT_PRODUCT_PARAM
    assert result.confidence == "embedding"


def test_embedding_returns_none_for_noise():
    result = router.route_by_embedding("xqzvplmrt")
    assert result is None

