"""
真实业务边界问句测试集（第二轮）
目标：压低购买/行政/技术/推荐场景的误判风险。
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from router import (  # noqa: E402
    INTENT_BUSINESS_INQUIRY,
    INTENT_COMPETITOR,
    INTENT_GENERAL_ADMIN,
    INTENT_GREETING,
    INTENT_PRODUCT_PARAM,
    INTENT_SCENE_RECOMMEND,
    route_by_rules,
)


def _intent(message: str) -> str | None:
    result = route_by_rules(message)
    return result.intent if result else None


@pytest.mark.parametrize(
    "message",
    [
        "我不懂技术，我想购买你们公司的产品，可以给我介绍下吗",
        "想买一台电镜，麻烦推荐下方案",
        "现在能下单吗，预算大概需要多少",
        "想采购SEM设备，流程怎么走",
        "订货后交付周期一般多久",
        "请问保修多久，质保政策是怎样的",
        "我想预约参观你们实验室",
        "有没有试样服务，怎么申请",
        "给我一个报价方案",
        "有现货吗，可以尽快发货吗",
        "我想买，但不懂参数，能先给个购买建议吗",
        "老师让我先问价格区间，后续再定配置",
        "我想联系销售同事聊采购",
        "准备招投标，想先了解商务配合",
        "付款方式支持哪些",
        "支持分期付款吗",
        "请发一版商务报价单",
        "我要给领导做采购汇报，先给我报价方向",
        "我们准备立项买设备，先聊下预算范围",
        "想购置一台入门机型，先沟通商务信息",
    ],
)
def test_business_high_frequency_cases(message: str):
    assert _intent(message) == INTENT_BUSINESS_INQUIRY


@pytest.mark.parametrize(
    "message",
    [
        "你们公司地址在哪",
        "售后电话多少",
        "官网网址是多少",
        "工作时间是几点到几点",
        "如何联系人工客服",
        "我要投诉服务问题",
        "请给我公司联系方式",
        "你们负责人是谁",
        "你们公司老板是谁",
        "公司在合肥哪个区",
        "邮箱联系方式发我一下",
        "售后热线是多少",
    ],
)
def test_admin_high_frequency_cases(message: str):
    assert _intent(message) == INTENT_GENERAL_ADMIN


@pytest.mark.parametrize(
    "message",
    [
        "介绍一下SEM3200",
        "SEM5000X分辨率是多少",
        "SEM3200支持哪些探测器",
        "W-band EPR的真空系统怎么设计",
        "EPR200-Plus 的微波频率参数是多少",
        "量子钻针型号有哪些选配",
        "AWG软件支持第三方导入吗",
        "TDC时间分辨率表现如何",
        "这个型号的稳定性怎么样",
        "这个设备灵敏度能到多少",
        "是否支持自动化采集",
        "功能配置能详细讲一下吗",
    ],
)
def test_technical_high_frequency_cases(message: str):
    assert _intent(message) == INTENT_PRODUCT_PARAM


@pytest.mark.parametrize(
    "message",
    [
        "我想测纳米材料中的形貌分析，推荐哪款仪器",
        "半导体检测场景适合什么设备",
        "食品安全样本分析推荐什么方案",
        "地质勘探应用你们有哪些成熟案例",
        "光催化研究场景建议用哪款",
        "生命科学里做自由基检测该选什么",
        "锂电池检测的应用场景下怎么选型",
        "工业失效分析推荐哪套设备",
        "想做微观结构观察，推荐哪款",
        "针对教学实验室，建议什么机型",
    ],
)
def test_scene_recommend_high_frequency_cases(message: str):
    assert _intent(message) == INTENT_SCENE_RECOMMEND


@pytest.mark.parametrize(
    "message",
    [
        "对比蔡司你们的优势是什么",
        "和日立相比你们有什么不同",
        "Thermo 的设备和你们哪个好",
        "Bruker 的方案和你们能比较吗",
        "Zeiss 在这个场景下和你们差异在哪",
        "对比赛默飞你们的服务优势是什么",
        "牛津的方案和你们怎么比",
        "JEOL 的电镜和你们谁更适合材料方向",
    ],
)
def test_competitor_high_frequency_cases(message: str):
    assert _intent(message) == INTENT_COMPETITOR


@pytest.mark.parametrize(
    "message",
    [
        "你是谁",
        "你好",
        "hi",
        "hello",
        "在吗",
        "谢谢",
        "再见",
        "sdjflksjdflksj",
        "讲个笑话",
        "我想要一个免费的量子物理",
    ],
)
def test_greeting_or_open_domain_fallback_cases(message: str):
    # 这类非业务问句，要么规则直判 greeting，要么交给 LLM 兜底。
    # 目标是避免误判到商务/行政/技术。
    intent = _intent(message)
    assert intent in {INTENT_GREETING, None}

