# ru-academic-amendment-ai 中文说明

对俄语学术文本（ВАК 论文、学位论文、会议稿、课程作业）做"去机械化表达"的命令行工具：**先量化，再定位，再改写，最后用门禁把改写结果拦一遍**。

## 它不做什么

不输出"AI 百分比"。检测器的权重、训练语料、阈值都不公开，任何声称能复现该数字的工具都是编造。本工具只输出**可核对的计数**和"哪些句子最可预测"的定位。

已验证的反例：一份句长 CV 0.71、术语密集、含 11 条带页码脚注的俄语论文，仍被判 **71,56 % 强特征**。单项指标不决定结果。

## 安装

```bash
git clone https://github.com/kdlkdl111/ru-academic-amendment-ai.git
cd ru-academic-amendment-ai
python3 -m pip install -e .
```

Python ≥ 3.9，核心零依赖（`.docx` 用标准库解包）。可选：`pip install -e ".[docx]"` 生成 Word 报告。

## 五个命令

```bash
ru-amend scan manuscript.docx              # 量化
ru-amend mark manuscript.docx -o out/report -f all   # 定位 + 生成 md/html/docx 报告
ru-amend rewrite manuscript.docx -o revised.txt      # 需 API key，可选
ru-amend gate manuscript.docx revised.txt            # 八项门禁，FAIL 时退出码 1
ru-amend compare manuscript.docx revised.txt         # 前后对比，含变差的指标
```

`gate` 的退出码可直接用于 CI。

## 八项门禁

| 代码 | 检查 | 是否阻断交付 |
|---|---|---|
| G1 | 未新增数字 | 是 |
| G2 | 结论未被重写（相似度代理） | 警告 |
| G3 | 术语、引号术语、音标例证保留 | 是 |
| G4 | 引证、页码、脚注数量不变 | 是 |
| G5 | 限定语（`как правило`、`по данным`）保留 | 警告 |
| G6 | 缺失数据标为 `【дополнить: …】` | — |
| G7 | 前后用同一套测量规则 | — |
| G8 | `ё`、`«»`、长破折号未被改动 | 是 |

G8 的理由：这三个字符是 ГОСТ Р 7.0.5 要求的；公开实测显示仅替换它们就能让某检测器从 63,86 % 降到 0 %。那是检测器假象，不是编辑改进。本工具只报告密度，**不动字符**。

## LLM 改写

兼容任意 OpenAI 接口：

```bash
export RU_AMEND_API_BASE=https://api.openai.com/v1
export RU_AMEND_MODEL=gpt-4o-mini
export RU_AMEND_API_KEY=sk-...
```

不花钱先看提示词：`ru-amend rewrite 稿件.docx --dry-run`。

系统提示词禁止新增事实、改变确定程度、替换术语；需要作者才能提供的信息必须留 `【дополнить: …】` 占位符。返回的每个片段还要过本地校验：新增数字、丢失引证、丢失引号术语、长度膨胀超过 2.5 倍——任一命中即**拒绝该片段**，保留原句并报告。

## 技能包

仓库内含 `skill/`，是给 agent 用的编辑规则书（SKILL.md + 四份参考 + 报告模板）。安装到用户级：

```bash
cp -R skill ~/.workbuddy/skills/ru-academic-amendment-ai
```

## 已知局限

1. 阈值为启发式，无公开俄语语料基准；`CV < 0.55` 只表示"节奏异常均匀"，不表示"会被标记"。
2. 检测器存在版本漂移，同一文本月度间可差 30–35 分。
3. 报告分母不可靠：某真实报告中 153/286 个"句子"来自参考文献表，而文献表只占 14,3 % 字符。

## 边界

用于自己写的稿子被误判，是正当的；用于让代写文本通过审查，不是。这条线不在技术，而在文中的判断是不是作者自己的。工具对此的态度是间接的：它拒绝替你编造细节，并把每处待补信息列成清单。

## 许可证

MIT。
