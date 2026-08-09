# ResearchTrace 简体中文界面指南

## 语言行为

- 默认语言：`zh-CN`
- 可选语言：`zh-CN`、`en-US`
- 旧值 `en` 会迁移为 `en-US`
- 非法 locale 回退为 `zh-CN`
- 选择保存在 `localStorage` 的 `researchtrace.locale`
- `<html lang>` 随界面语言同步

技术标识符、路径、命令、UUID、SHA-256、API/CLI/HTTP 名称以及用户程序的
stdout/stderr 保持原文。后端 API 枚举值不被改写；显示层只翻译已知值。

## 当前词典核验

2026-07-29 的真实脚本检查结果：

```text
en.json keys=347
zh-CN.json keys=347
english_only=0
chinese_only=0
empty_values=0
non_string_values=0
placeholder_differences=0
```

正式 SPA bundle 同时包含中文与英文文本。该检查是静态 bundle 检查，不等同于
浏览器端 Journey，因此 `frontend_browser_journey_verified=false`。

## 报告翻译问题

请记录页面、原文、当前译文、建议译文以及必要的截图；不得在报告中包含凭证、
用户数据或本机绝对路径。
