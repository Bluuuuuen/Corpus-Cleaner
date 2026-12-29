# 人工核对配置

本目录存放逐篇核对后的配置，每篇论文一个 JSON 文件，文件名自定。程序按 `source_sha256` 匹配 PDF，仅对内容完全相同的文件生效。配置可能含有论文原文，默认不纳入 Git。

由 `python scripts/review.py prepare` 创建，字段如下。版面块编号见页面标注图与任务清单。

```json
{
  "source_sha256": "由程序填写",
  "title": "论文首页的完整题名",
  "pages": {
    "1": {"ok": true},
    "2": {"keep": ["2:7"], "drop": ["2:3"], "order": ["2:1", "2:7", "2:5"]}
  },
  "items": {
    "4:3": {"text": "E = (a + b)/c (1)"},
    "5:2": {"fixes": {"γ = ᵃ₍b₎.": "γ = a/b."}},
    "6:1": {"ok": true},
    "7:4": {"text": "…", "uncertain": "下标无法辨认"},
    "7:6": {"with": "7:4"}
  },
  "hyphens": {"geome-tries": "geometries", "low-carbon": "low-carbon"},
  "footnotes": {"2:30": "delete"},
  "gaps": {"公式 (3) 未见于行末": "原文编号缺失"}
}
```

- `text` 以 `\n` 分行；公式夹在句子中时加 `"join": true`。
- `with` 表示该任务的内容已写入另一任务的 `text`，用于同一公式被拆分的情形。
- `note` 说明转写结果与 PDF 字符或结构不符的原因。
- `footnotes` 仅依用户决定填写 `keep` 或 `delete`。
- `replacements` 可用于其他文字更正，左侧为自动输出的原文，右侧为更正。

含有 `abstract`、`equations` 等字段的配置为完整配置，版面范围与公式均经逐篇核对，程序直接采用，不再自动判断版面。
