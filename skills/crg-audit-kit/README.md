# crg-audit-kit

**底座无关的验收初审技能包。** 四道硬闸门 + 一套句级预打标，把"我觉得可以了"换成机器先出结论、人再拍板。

- 版本：`1.0.1`（见 `VERSION`）
- 依赖：Python 3.8+；`node` 可选（没有则 JS 判据降级，报告需声明）
- 许可证：Apache-2.0
- 自测：`python3 tests/run_all.py` → 48/48

---

## 一分钟接入

```bash
python3 scripts/gate_g1_secrets.py deliverable.html report.docx   # 0 通过 / 2 阻断
python3 scripts/gate_integrity.py deliverable.html                # 截断、结构、内嵌图
python3 scripts/gate_arithmetic.py ratio --num 73550 --den 1728242 --reported 4.26 --as-percent
python3 scripts/gate_provenance.py deliverable.html --against baseline.html   # 代次
```

退出码：`0` 通过 · `2` 阻断 · `1` 用法/环境错（**不得当作通过**）。

然后按 `references/output_schema.md` 交回执：**防偽編號**（`sha256[:16]`）+ 三栏签收（阻断 / 风险 / 待人拍板）。

---

## 四道闸门管什么、不管什么

| 闸门 | 管 | 不管 |
|---|---|---|
| G1 凭证 | 已知识别的令牌、私钥头；标签切碎、实体编码、base64 包裹 | 自制格式密钥、短 base64 串 |
| G2 完整性 | 截断、结构失衡、JS 编译、内嵌图解码、CSV 列数、基线哈希 | 内容真伪（删了段落它不知道） |
| G3 算术 | 比率、加权汇总、列加总、父子项对账 | 单位换算、口径选择 |
| G4 代次 | 与指派的基线比新旧（顶层声明集 + 版本串） | 改得好不好、同声明内的重写 |

**共性**：四道闸门都只能说"没抓出问题"。能不能发，是人的权柄（宪制 C1）。

---

## 多模型挂载（与底座解耦）

### A. Skill 目录挂载（Codex / Claude Code / 本地 CLI Agent）

把本目录整体放到 Agent 的 skill 路径下即可。Agent 收到"审一下"时按本文件先跑 `scripts/`，再出预打标报告。

```
<skills>/crg-audit-kit/
├── SKILL.md          # 入口协议（含四宪制、路由表、标签规范）
├── references/       # 判据说明、画面清单、回执模板
├── scripts/          # 四道闸门
└── tests/            # 回归用例
```

关键：**先跑脚本，再写字**。反过来就成了"先有结论再找证据"。

### B. 气隙对话框（Gemini / ChatGPT / Grok / 豆包）

无状态用法：把 `SKILL.md` + `references/gates.md` + `references/output_schema.md` 粘进系统提示词，再投喂待审交付物。

气隙模式下跑不了脚本，必须**显式降级**：
- 算术只能手算一遍，并在回执里写"未用 G3 复算，手算为 X"。
- 代次无法判，回执里写"未指派基线 / 不可判"，**不许凭印象判新旧**。
- 凭证靠阅读不可靠（模型会漏），回执里写"未用 G1 扫描"。

### C. GitHub Action

```yaml
- uses: Deepmind-hub777/CRG-CGI-SLM-Lab/skills/crg-audit-kit@main
  with:
    files: "docs/report.html data/table.csv"
    baseline: "docs/baseline.html"
```

`action.yml` 会跑完四道闸门，输出 `verdict`（`clean` / `blocked`）与 `report`（JSON 回执）。

---

## v1.0.0 → v1.0.1 修了什么

原包自带一份"ALL_TESTS_PASSED"的自测日志，但同一段日志里同时有 `NameError: name 'sys' is not defined`。外部复跑后确认三处 P0、四处 P1：

| 编号 | 洞 | v1.0.0 行为 | v1.0.1 |
|---|---|---|---|
| P0-1 | **代次失明** | 2.79MB 的旧代次 HTML 两道闸门全 PASS | 新增 G4 `gate_provenance.py`，与基线比顶层声明集，判 `SAME/AHEAD/SUPERSEDED/DIVERGED` |
| P0-2 | **截断假通过** | 标签平衡但 JS 断在半句 → rc=0；`.js/.md/.csv` 截断完全不查 | HTML 逐 script 块 `node --check`，错误落在末行即判截断；四类文本全覆盖 |
| P0-3 | **凭证可绕过** | `<p>ghp_<b>123…</b></p>` 被标签切碎 → rc=0；base64 包裹 → rc=0 | 四通道：`raw`/`tagmerged`（去标签不插空格）/`unescaped`/`b64` |
| P1-1 | `csv-sum` 静默跳过空格 | 3 行只加 2 行仍 PASS | 报 `rows_total/counted/skipped`，有跳过即 MISMATCH（`--allow-empty` 可豁免） |
| P1-2 | 哈希锁形同虚设 | 1 字符前缀即视为锁定 | 前缀 < 8 字符拒绝执行（rc=1） |
| P1-3 | 无加权汇总 | 只能算单比率 | 新增 `agg`：`Σnum/Σden` |
| P1-4 | `json-sum` 崩溃 | 对 list 抛 `TypeError` | `--index` 语义与报错修好 |

每条洞都在 `tests/run_all.py` 里有对应反例，改判据必须同步改用例。

---

## 目录

```
crg-audit-kit/
├── SKILL.md                      # 入口协议：四宪制、路由表、四标签、三栏收口
├── README.md
├── VERSION
├── CHANGELOG.md
├── action.yml
├── scripts/
│   ├── gate_g1_secrets.py
│   ├── gate_integrity.py
│   ├── gate_arithmetic.py
│   └── gate_provenance.py
├── references/
│   ├── gates.md                  # 每道闸门的参数、判据、反例
│   ├── visual_checklist.md       # 画面四维（裁切/字号/符号/对比度）
│   └── output_schema.md          # 回执模板与四条禁令
├── tests/run_all.py              # 48 项正反用例
└── examples/                     # 可直接跑的最小样例
```

---

## 边界

这个包**不评价**设计、文风、叙事、论证是否成立。它只拦"能机器判且判错代价最高"的四类：泄密、断句、算错、旧版。
