# packages/prompts 目录与命名规范

对应技术方案 §5.4 的四层装配：

```
prompts/templates/
  system/{version}.md                        # 层① 静态系统层（角色 + G6 负面清单 + G3 语言卫生）
  u1_intent_normalization/{version}.md        # 层③ U1 任务模板（语言无关：指令 + 输出约定）
  u2_{event_type}/{version}.md                # 层③ U2 任务模板（语言无关：指令 + DraftOutput JSON Schema）
  fewshot/u2_{event_type}/{version}/{lang}.md # 层④ 语言 few-shot 层（每语言 3–5 例，纯示例无额外指令）
```

层②（空间上下文层：检索结果、成员语言、称呼习惯）不是静态文件——它在运行时由调用方（U1/U2 编排代码）拼装，装配顺序中作为一段可变文本插入层①与层③之间。

## 命名约定

- `{version}` 为三段式 semver（如 `1.0.0`），不含前导 `v`。
- `{event_type}` ∈ `issue_request` / `recognition` / `clarification`（对应技术方案 3.2 的三类人类事件；新增事件类型需先过产品文档同权评审，禁止随意扩展）。
- `{lang}` 为 ISO 639-1 二字码（`zh` / `en`，D4 首版；`tl` / `id` 在 E6-T01 补齐）。
- 同一 `{version}` 下 U2 任务模板与其 few-shot 必须同步存在；loader 缺一律报错，不做静默降级。

## 版本演进规则

- Prompt 内容变更（措辞、few-shot 增删、schema 描述调整）一律新增版本目录，不覆写已发布版本——已投产的调用方可继续引用旧版本直到显式升级。
- 版本变更必须过 AI 评测回归门（E6-T02），本规范仅约定目录结构，评测门禁在 E6-T02 建立。
