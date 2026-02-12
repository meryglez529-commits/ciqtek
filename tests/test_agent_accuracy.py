"""
国仪量子智能客服 Agent 准确度测试
共 100 个测试用例，覆盖：
  - 意图路由（规则层）
  - 型号提取
  - 产品线识别
  - 联系信息提取
  - 边界 / 歧义场景
"""
import sys
import os
import pytest

# 让 import 能找到项目根目录的模块
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import router
from router import (
    route_by_rules, _extract_models, _detect_product_line,
    check_contact_response, RouteResult,
    INTENT_PRODUCT_PARAM, INTENT_MODEL_COMPARE, INTENT_SCENE_RECOMMEND,
    INTENT_FAULT_REPAIR, INTENT_BUSINESS_INQUIRY, INTENT_COMPETITOR,
    INTENT_GENERAL_ADMIN, INTENT_GREETING, INTENT_PROVIDE_CONTACT,
    PRODUCT_LINE_SEM, PRODUCT_LINE_UNKNOWN,
)
from lead_strategy import extract_contact_info
from session_manager import SessionState


# ============================================================
# 辅助函数
# ============================================================

def assert_intent(message: str, expected_intent: str, allow_llm_fallback: bool = False):
    """
    断言规则路由的意图分类结果。
    allow_llm_fallback=True 时，route_by_rules 返回 None 也视为可接受
    （表示该用例需要 LLM 兜底，不算规则层错误）。
    """
    result = route_by_rules(message)
    if result is None:
        if allow_llm_fallback:
            pytest.skip(f"规则未命中，需 LLM 兜底: '{message}'")
        else:
            pytest.fail(f"规则未命中（返回 None），期望 intent={expected_intent}: '{message}'")
    assert result.intent == expected_intent, (
        f"意图不匹配: '{message}'\n"
        f"  期望: {expected_intent}\n"
        f"  实际: {result.intent}"
    )


def make_session(lead_prompted: bool = False) -> SessionState:
    """构造一个模拟 session，用于测试留资回复识别"""
    s = SessionState("test-session")
    s.lead_prompted = lead_prompted
    return s


# ============================================================
# 一、寒暄 / 模糊意图（10 条）
# ============================================================

class TestGreeting:
    """测试寒暄/打招呼类消息的路由"""

    def test_01_nihao(self):
        assert_intent("你好", INTENT_GREETING)

    def test_02_ninhao(self):
        assert_intent("您好", INTENT_GREETING)

    def test_03_hello(self):
        assert_intent("hello", INTENT_GREETING)

    def test_04_hi(self):
        assert_intent("hi", INTENT_GREETING)

    def test_05_zaima(self):
        assert_intent("在吗", INTENT_GREETING)

    def test_06_nishishei(self):
        assert_intent("你是谁", INTENT_GREETING)

    def test_07_xiexie(self):
        assert_intent("谢谢", INTENT_GREETING)

    def test_08_zaijian(self):
        assert_intent("再见", INTENT_GREETING)

    def test_09_baibai(self):
        assert_intent("拜拜", INTENT_GREETING)

    def test_10_hi_english(self):
        assert_intent("Hi there", INTENT_GREETING)


# ============================================================
# 二、竞品相关（12 条）
# ============================================================

class TestCompetitor:
    """测试竞品品牌提及的路由"""

    def test_11_zeiss(self):
        assert_intent("蔡司的电镜怎么样", INTENT_COMPETITOR)

    def test_12_hitachi(self):
        assert_intent("日立的SEM和你们比哪个好", INTENT_COMPETITOR)

    def test_13_thermofisher(self):
        assert_intent("赛默飞的产品有什么特点", INTENT_COMPETITOR)

    def test_14_jeol(self):
        assert_intent("捷欧路的电镜分辨率多少", INTENT_COMPETITOR)

    def test_15_bruker(self):
        assert_intent("布鲁克的探测器能配到你们电镜上吗", INTENT_COMPETITOR)

    def test_16_phenom(self):
        assert_intent("飞纳台式电镜和你们的比较", INTENT_COMPETITOR)

    def test_17_tescan(self):
        assert_intent("泰思肯和国仪量子哪个好", INTENT_COMPETITOR)

    def test_18_zeiss_english(self):
        assert_intent("zeiss的场发射电镜性能怎么样", INTENT_COMPETITOR)

    def test_19_oxford(self):
        assert_intent("能搭配牛津的能谱仪吗", INTENT_COMPETITOR)

    def test_20_competitor_with_model(self):
        assert_intent("蔡司GeminiSEM和SEM5000X哪个好", INTENT_COMPETITOR)

    def test_21_competitor_thermo_english(self):
        assert_intent("thermo fisher的双束系统怎么样", INTENT_COMPETITOR)

    def test_22_jeol_english(self):
        assert_intent("JEOL的钨灯丝电镜和你们SEM3300比较下", INTENT_COMPETITOR)


# ============================================================
# 三、商务询价（12 条）
# ============================================================

class TestBusinessInquiry:
    """测试商务/价格相关消息的路由"""

    def test_23_price(self):
        assert_intent("SEM5000X多少钱", INTENT_BUSINESS_INQUIRY)

    def test_24_quote(self):
        assert_intent("能给一份报价吗", INTENT_BUSINESS_INQUIRY)

    def test_25_budget(self):
        assert_intent("我们预算200万够不够买一台场发射电镜", INTENT_BUSINESS_INQUIRY)

    def test_26_purchase(self):
        assert_intent("怎么采购你们的电镜", INTENT_BUSINESS_INQUIRY)

    def test_27_discount(self):
        assert_intent("年底有折扣吗", INTENT_BUSINESS_INQUIRY)

    def test_28_bid(self):
        assert_intent("你们参加招投标吗", INTENT_BUSINESS_INQUIRY)

    def test_29_delivery(self):
        assert_intent("SEM3200交期多长", INTENT_BUSINESS_INQUIRY)

    def test_30_payment(self):
        assert_intent("付款方式有哪些", INTENT_BUSINESS_INQUIRY)

    def test_31_how_to_buy(self):
        assert_intent("我想买一台SEM，怎么买", INTENT_BUSINESS_INQUIRY)

    def test_32_inquiry(self):
        assert_intent("请发一份询价单", INTENT_BUSINESS_INQUIRY)

    def test_33_in_stock(self):
        assert_intent("SEM4000Pro有现货吗", INTENT_BUSINESS_INQUIRY)

    def test_34_price_range(self):
        assert_intent("钨灯丝电镜价格大概多少", INTENT_BUSINESS_INQUIRY)


# ============================================================
# 四、故障维修（12 条）
# ============================================================

class TestFaultRepair:
    """测试故障/维修/报修类消息的路由"""

    def test_35_fault(self):
        assert_intent("我们的电镜出故障了", INTENT_FAULT_REPAIR)

    def test_36_repair(self):
        assert_intent("能安排维修吗", INTENT_FAULT_REPAIR)

    def test_37_wont_start(self):
        assert_intent("电镜无法开机了", INTENT_FAULT_REPAIR)

    def test_38_error(self):
        assert_intent("开机报错E1023", INTENT_FAULT_REPAIR)

    def test_39_broken(self):
        assert_intent("样品台坏了", INTENT_FAULT_REPAIR)

    def test_40_warranty(self):
        assert_intent("维保期过了还能报修吗", INTENT_FAULT_REPAIR)

    def test_41_vacuum(self):
        assert_intent("真空抽不上去了怎么办", INTENT_FAULT_REPAIR)

    def test_42_blurry(self):
        assert_intent("图像模糊是什么原因", INTENT_FAULT_REPAIR)

    def test_43_weak_signal(self):
        assert_intent("信号弱到看不清", INTENT_FAULT_REPAIR)

    def test_44_crash(self):
        assert_intent("操作软件死机了", INTENT_FAULT_REPAIR)

    def test_45_noise(self):
        assert_intent("设备运行噪声大", INTENT_FAULT_REPAIR)

    def test_46_drift(self):
        assert_intent("图像一直在漂移", INTENT_FAULT_REPAIR)


# ============================================================
# 五、通用行政（10 条）
# ============================================================

class TestGeneralAdmin:
    """测试公司信息/行政类消息的路由"""

    def test_47_address(self):
        assert_intent("你们公司地址在哪", INTENT_GENERAL_ADMIN)

    def test_48_phone(self):
        assert_intent("售后电话多少", INTENT_GENERAL_ADMIN)

    def test_49_website(self):
        assert_intent("官网网址是什么", INTENT_GENERAL_ADMIN)

    def test_50_contact(self):
        assert_intent("联系方式有哪些", INTENT_GENERAL_ADMIN)

    def test_51_where(self):
        assert_intent("你们公司在哪", INTENT_GENERAL_ADMIN)

    def test_52_complaint(self):
        assert_intent("我要投诉", INTENT_GENERAL_ADMIN)

    def test_53_human_service(self):
        assert_intent("转人工客服", INTENT_GENERAL_ADMIN)

    def test_54_hotline(self):
        assert_intent("售后热线", INTENT_GENERAL_ADMIN)

    def test_55_work_time(self):
        assert_intent("你们工作时间是几点到几点", INTENT_GENERAL_ADMIN)

    def test_56_location(self):
        assert_intent("合肥总部地址", INTENT_GENERAL_ADMIN)


# ============================================================
# 六、产品参数查询（12 条）
# ============================================================

class TestProductParam:
    """测试产品技术参数查询的路由"""

    def test_57_resolution(self):
        assert_intent("SEM5000X的分辨率是多少", INTENT_PRODUCT_PARAM)

    def test_58_magnification(self):
        assert_intent("SEM3300放大倍数多少", INTENT_PRODUCT_PARAM)

    def test_59_voltage(self):
        assert_intent("SEM4000Pro加速电压范围", INTENT_PRODUCT_PARAM)

    def test_60_spec(self):
        assert_intent("SEM2100参数规格", INTENT_PRODUCT_PARAM)

    def test_61_config(self):
        assert_intent("DB550的配置有哪些", INTENT_PRODUCT_PARAM)

    def test_62_vacuum(self):
        assert_intent("SEM5000X真空度要求", INTENT_PRODUCT_PARAM)

    def test_63_detector(self):
        assert_intent("SEM4000X探测器有几种", INTENT_PRODUCT_PARAM)

    def test_64_sample_stage(self):
        assert_intent("HEM6000样品台参数", INTENT_PRODUCT_PARAM)

    def test_65_performance(self):
        assert_intent("SEM5000Pro性能怎么样", INTENT_PRODUCT_PARAM)

    def test_66_tech_spec(self):
        assert_intent("DB560技术指标", INTENT_PRODUCT_PARAM)

    def test_67_model_only(self):
        """只提到型号，没有参数关键词，也应归为参数查询"""
        assert_intent("介绍一下SEM3200", INTENT_PRODUCT_PARAM)

    def test_68_model_lowercase(self):
        assert_intent("sem5000x的规格", INTENT_PRODUCT_PARAM)


# ============================================================
# 七、型号对比（10 条）
# ============================================================

class TestModelCompare:
    """测试型号对比类消息的路由"""

    def test_69_two_models(self):
        assert_intent("SEM5000X和SEM4000Pro有什么区别", INTENT_MODEL_COMPARE)

    def test_70_compare_word(self):
        assert_intent("SEM3300和SEM3200对比一下", INTENT_MODEL_COMPARE)

    def test_71_which_better(self):
        assert_intent("SEM5000X和SEM5000Pro哪个好", INTENT_MODEL_COMPARE)

    def test_72_difference(self):
        assert_intent("SEM4000X跟SEM4000Pro差异在哪", INTENT_MODEL_COMPARE)

    def test_73_db_compare(self):
        assert_intent("DB550和DB560有什么不同", INTENT_MODEL_COMPARE)

    def test_74_three_models(self):
        assert_intent("SEM5000X SEM5000Pro SEM4000Pro 这三个怎么选", INTENT_MODEL_COMPARE)

    def test_75_compare_tungsten(self):
        assert_intent("SEM3300和SEM2100比较", INTENT_MODEL_COMPARE)

    def test_76_lowercase_compare(self):
        assert_intent("sem3200和sem3300区别", INTENT_MODEL_COMPARE)

    def test_77_mixed_case(self):
        assert_intent("Sem5000x和sem4000pro哪个好", INTENT_MODEL_COMPARE)

    def test_78_hem_compare(self):
        assert_intent("HEM6000和SEM5000X对比一下", INTENT_MODEL_COMPARE)


# ============================================================
# 八、场景推荐（10 条）
# ============================================================

class TestSceneRecommend:
    """测试应用场景推荐的路由"""

    def test_79_nano_observation(self):
        assert_intent("我要观察纳米材料的微观结构，推荐哪款电镜", INTENT_SCENE_RECOMMEND)

    def test_80_biology(self):
        assert_intent("生物样品成像用什么电镜合适", INTENT_SCENE_RECOMMEND)

    def test_81_failure_analysis(self):
        assert_intent("做芯片失效分析需要什么样的SEM", INTENT_SCENE_RECOMMEND)

    def test_82_teaching(self):
        assert_intent("大学教学实验室适合哪款电镜", INTENT_SCENE_RECOMMEND)

    def test_83_metal_fracture(self):
        assert_intent("金属断口分析推荐用哪个型号", INTENT_SCENE_RECOMMEND)

    def test_84_powder(self):
        assert_intent("粉末形貌检测建议用哪款", INTENT_SCENE_RECOMMEND)

    def test_85_coating(self):
        assert_intent("薄膜截面观察用什么SEM", INTENT_SCENE_RECOMMEND)

    def test_86_fiber(self):
        assert_intent("纤维材料的微观结构分析用什么设备", INTENT_SCENE_RECOMMEND)

    def test_87_semiconductor(self):
        assert_intent("半导体行业检测推荐什么型号", INTENT_SCENE_RECOMMEND)

    def test_88_recommend_general(self):
        assert_intent("我们实验室需要一台场发射SEM，选哪个好", INTENT_SCENE_RECOMMEND)


# ============================================================
# 九、联系信息提取（8 条）
# ============================================================

class TestContactExtraction:
    """测试从用户消息中提取联系信息的准确度"""

    def test_89_phone(self):
        info = extract_contact_info("我的电话是13912345678")
        assert info.get("phone") == "13912345678"

    def test_90_email(self):
        info = extract_contact_info("邮箱 zhangsan@pku.edu.cn")
        assert info.get("email") == "zhangsan@pku.edu.cn"

    def test_91_name_wojiao(self):
        info = extract_contact_info("我叫张三")
        assert info.get("name") == "张三"

    def test_92_name_colon(self):
        info = extract_contact_info("姓名：李四")
        assert info.get("name") == "李四"

    def test_93_unit_university(self):
        info = extract_contact_info("我是来自清华大学的")
        assert "清华大学" in info.get("unit", "")

    def test_94_unit_institute(self):
        info = extract_contact_info("在中科院物理研究所工作")
        assert "物理研究所" in info.get("unit", "")

    def test_95_full_contact(self):
        msg = "我叫王五，来自北京大学，电话15812345678"
        info = extract_contact_info(msg)
        assert info.get("name") == "王五"
        assert info.get("phone") == "15812345678"
        assert "北京大学" in info.get("unit", "")

    def test_96_unit_company(self):
        info = extract_contact_info("单位：华为技术有限公司 电话13700001111")
        assert "华为" in info.get("unit", "")
        assert info.get("phone") == "13700001111"


# ============================================================
# 十、型号提取准确度（6 条）
# ============================================================

class TestModelExtraction:
    """测试型号正则提取的准确度"""

    def test_97_sem5000x(self):
        models = _extract_models("SEM5000X的分辨率")
        assert "SEM5000X" in models

    def test_98_db550(self):
        models = _extract_models("DB550双束系统")
        assert "DB550" in models

    def test_99_hem6000(self):
        models = _extract_models("HEM6000高速电镜")
        assert "HEM6000" in models

    def test_100_multiple_models(self):
        models = _extract_models("SEM3300和SEM2100哪个好")
        assert "SEM3300" in models
        assert "SEM2100" in models

    def test_101_lowercase(self):
        models = _extract_models("sem4000pro的参数")
        assert "SEM4000PRO" in models

    def test_102_with_space(self):
        models = _extract_models("SEM 5000X很贵吗")
        assert "SEM5000X" in models


# ============================================================
# 十一、边界与歧义场景（8 条）
# ============================================================

class TestEdgeCases:
    """测试边界场景、多意图、歧义输入"""

    def test_103_greeting_too_long_not_greeting(self):
        """长消息里含寒暄词，不应被归为寒暄"""
        result = route_by_rules("你好，我想了解一下SEM5000X的详细参数")
        assert result is not None
        assert result.intent != INTENT_GREETING

    def test_104_competitor_overrides_business(self):
        """竞品优先级高于商务"""
        result = route_by_rules("蔡司电镜多少钱")
        assert result is not None
        assert result.intent == INTENT_COMPETITOR

    def test_105_competitor_overrides_fault(self):
        """竞品优先级高于故障"""
        result = route_by_rules("日立的电镜坏了能修吗")
        assert result is not None
        assert result.intent == INTENT_COMPETITOR

    def test_106_empty_message(self):
        """空消息应返回 None（交给 LLM 或前端拦截）"""
        result = route_by_rules("")
        assert result is None

    def test_107_random_text(self):
        """无关文本，规则无法命中"""
        result = route_by_rules("今天天气真不错")
        assert result is None

    def test_108_business_overrides_fault(self):
        """商务优先级高于故障"""
        result = route_by_rules("设备维修的价格是多少")
        assert result is not None
        assert result.intent == INTENT_BUSINESS_INQUIRY

    def test_109_provide_contact_with_session(self):
        """上轮有留资引导 + 当前消息含手机号 → 留资回复"""
        session = make_session(lead_prompted=True)
        result = check_contact_response("我的电话13800138000", session)
        assert result is not None
        assert result.intent == INTENT_PROVIDE_CONTACT

    def test_110_provide_contact_no_prompt(self):
        """上轮没有留资引导 → 不应识别为留资回复"""
        session = make_session(lead_prompted=False)
        result = check_contact_response("我的电话13800138000", session)
        assert result is None
