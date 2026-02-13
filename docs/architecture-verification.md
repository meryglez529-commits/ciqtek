# 新架构一致性检查清单

用于确认代码是否按「留资 + 竞品/故障硬规则 + 其余统一主流程」执行。

---

## 1. 路由 `router.route()` 只做三件事

**文件**: `router.py`

- [x] **步骤 1**: `check_contact_response(message, session)` → 命中则返回 `provide_contact`
- [x] **步骤 2**: `route_by_hard_rules(message)` → 命中则返回 `competitor` 或 `fault_repair`
- [x] **步骤 3**: 否则返回 `RouteResult(INTENT_UNIFIED, ...)`，**不调用** `route_by_llm_structured`、`route_by_rules`、`route_by_embedding`、`route_by_llm`

**当前代码**（约 290–303 行）符合：只调用 contact 检查 + hard_rules，其余直接 `return RouteResult(INTENT_UNIFIED, ...)`。

---

## 2. 服务端分发 `_handle_intent()` 只认四种意图

**文件**: `server.py`

- [x] `intent == INTENT_PROVIDE_CONTACT` → `_handle_contact_response`
- [x] `intent == INTENT_COMPETITOR` → `_handle_competitor_warm`
- [x] `intent == INTENT_FAULT_REPAIR` → `_handle_fault_warm`
- [x] `intent == INTENT_UNIFIED` → `_handle_unified_flow`
- [x] 兜底（其他 intent）→ 也走 `_handle_unified_flow`

**不应再被调用的旧 handler**（在新路由下不会进入）：`_handle_product_param`、`_handle_model_compare`、`_handle_scene_recommend`、`_handle_business_inquiry`、`_handle_competitor`（旧版）、以及固定话术的 greeting/general_admin。

**当前代码**（约 113–154 行）符合：只分支到上述四种 + 兜底统一。

---

## 3. 前端展示的 intent 标签来源

**文件**: `static/index.html`

- `meta` 事件里的 `data.intent` 来自 `route_result.intent`（即 `router.route()` 的返回值）。
- 若路由按新架构，则只有：`provide_contact` | `competitor` | `fault_repair` | `unified`。
- 前端 `INTENT_LABELS` 中应有 `unified: '智能回复'`，否则会显示原始值 `unified`。

若界面上仍出现「商务询价」「技术参数」，说明当时请求用的 `intent` 仍是 `business_inquiry` / `product_param`，即**当时跑的不是新路由**（例如旧进程未重启、或部署了旧版本）。

---

## 4. 如何自测确认

在项目根目录执行：

```bash
.venv/bin/python scripts/verify_new_architecture.py
```

或手动验证：

```python
import asyncio
import router

async def main():
    # 这两句在新架构下都必须返回 intent="unified"
    r1 = await router.route("我想咨询下电镜相关的产品", [], None)
    r2 = await router.route("我想看一下SEM5000X", [], None)
    assert r1.intent == router.INTENT_UNIFIED, f"expected unified, got {r1.intent}"
    assert r2.intent == router.INTENT_UNIFIED, f"expected unified, got {r2.intent}"
    print("OK: 两句话均走 unified")

asyncio.run(main())
```

若断言通过，说明路由按新架构执行；若失败，说明当前运行的 `router.route()` 仍包含旧逻辑（需检查是否误改或未重启）。
