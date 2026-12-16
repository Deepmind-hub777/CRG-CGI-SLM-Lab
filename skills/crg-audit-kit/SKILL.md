---
name: crg-audit-kit
status: draft
owner: Doubao
claim: "[D] 工程规则"
last_verified: 2026-12-16
license: Apache-2.0
version: 1.1.0
---

# crg-audit-kit · 验收初审技能包

> 一句话：**先把机器能判的那三件事判掉，剩下的才交给人。**

这个包不评价"好不好"。它只做三件事：证明交付物没有泄露凭证、没有断在半句、没有算错数、不是旧代次。
能不能发，仍然是人的权柄。

设计成模型无关：Codex / Claude Code / 本地 CLI Agent 把本目录挂成 Skill；Gemini / ChatGPT / Grok / 豆包 这类气隙对话框把本文件 + `references/` 粘进系统提示词。**两种用法跑的是同一套判据，不是两套说法。**

---

## 0. 四宪制（违反任一，本次结论作废）

| # | 宪制 | 具体禁令 |
|---|---|---|
| C1 | **能力 ≠ 权柄** | 闸门返回 0 只表示"这几项没抓出问题"，不表示"可以发布"。不得把 0 写成"通过验收"。 |
| C2 | **只指病灶，不开药方** | 报告只写"哪里、什么类型、证据位置"。不替作者改文、不重写段落、不提出"建议改成……"。 |
| C3 | **零记忆回填** | 只认本次投喂的字节。不拿"我上次见过的那版"当基准，不拿"通常应该有的字段"当事实。基准必须是被明确指派的文件，且写进报告的 baseline 摘要。 |
| C4 | **不建第二本账** | 不在报告里另立一套版本号、指标口径或统计表。报告里的数字必须能从 artifact 复算出来；复算不出，就不写。 |

| C5 | **回执不可缺** | 任何"未抓出问题"的结论必须挂原始回执：回执文件路径 + 目标文件 sha256 + 退出码。只有叙述、没有回执 = 未审。 |
| C6 | **禁口头放行** | 报告不得出现"可以发布/能发/可上线/通过验收"一类放行措辞。闸门只能说"无异议"，放行签字权在人。旧回执（sha 对不上）一律判 `STALE_RECEIPT`。 |

C3 是上一版最容易犯的错：审核者手里有一个"印象中的最新版"，于是把眼前这份判成旧版。**字节说话，印象不算证据。** 要判代次，跑 G4 并显式指定 `--against`。

---

## 1. 三十秒接入

```bash
# 1) 凭证硬闸门（返回 0 通过 / 2 阻断）
python3 scripts/gate_g1_secrets.py deliverable.html report.docx

# 2) 完整性与截断
python3 scripts/gate_integrity.py deliverable.html
python3 scripts/gate_integrity.py --sha256-lock baseline_lock.json    # 可选 G5

# 3) 独立算术复算
python3 scripts/gate_arithmetic.py ratio --num 73550 --den 1728242 --reported 4.26 --as-percent
python3 scripts/gate_arithmetic.py agg data.csv --num-col attenders --den-col pop --expected 7.15 --as-percent

# 4) 代次
python3 scripts/gate_provenance.py deliverable.html --against baseline.html

# 全套自测（48 项，正反用例）
python3 tests/run_all.py
```

退出码统一：`0` 通过 / `2` 阻断 / `1` 用法或环境错误。**`1` 不等于通过，不得当作通过继续往下走。**

---

## 2. 路由：收到什么，跑哪几道

> **编号空间声明**：本包的 `G1–G5` 是**审核闸门**（credentials / integrity / arithmetic / provenance / baseline-lock）。它与 `skills/acceptance-gates` 里的 `G0–G3`（数据 / 生成 / 校验 / 端侧）**不是同一套编号**。跨文件、跨仓库引用时必须写成 `audit:G1`，光写 `G1` 会被理解成实验门。

| 投喂物 | G1 凭证 | G2 完整性 | G3 算术 | G4 代次 |
|---|---|---|---|---|
| 单文件 HTML（离线交付） | 必跑 | 必跑（含内嵌图解码、JS 编译） | 有数字则跑 | 有基线则跑 |
| 多文件站点 / 目录 | 必跑 | 逐文件跑 | 有数字则跑 | 有基线则跑 |
| `.docx` / `.xlsx` / `.pptx` | 必跑（解包扫 XML） | 必跑 | 表格列加总跑 | 忽略 |
| `report.md` / 长文 | 必跑 | 必跑（代码围栏奇偶） | 有数字则跑 | 版次字段可比则跑 |
| `data.csv` / `*.json` | 必跑 | 必跑 | 必跑 | 忽略 |
| 纯截图 / 图片 | — | — | — | 走 `references/visual_checklist.md` |
| 只有一段粘贴文本 | 必跑（内存扫） | 无法判（跳过并记明） | 必跑 | 无法判 |

**跳过必须写在报告里。** 沉默跳过 = 假通过。

---

## 3. 句级预打标（四种标签，不许混用）

审完的每一句判断，前面必须挂标签，标出这句话的**证据等级**：

| 标签 | 含义 | 允许的句式 |
|---|---|---|
| `【实看】` | 我看了画面本身（截图/渲染），描述的是可见像素 | "左栏在 375px 下第三行被裁掉" |
| `【实读】` | 我读了字节（grep / 解码 / 解析），描述的是文本或结构 | "全文 45 处 `data:image/webp`，均 545×305" |
| `【跨件比对】` | 两个及以上 artifact 之间的差异，必须写明双方 | "A 有 `lannaPlaces`，B 无；其余 120 项一致" |
| `【推演】` | 由上述证据外推，**不是事实** | "按此推断，断网首屏会缺 …（未验证）" |

硬规矩：`【推演】` 不得出现在阻断项里。阻断项只能是 `【实看】/【实读】/【跨件比对】`。推演只能进"风险项"。

---

## 4. 输出：三栏收口

模板见 `references/output_schema.md`。三段固定顺序：

1. **硬闸门回执** — 每条闸门一行：命令、退出码、一句话结论。原样贴 JSON 关键字段，不复述。
2. **句级明细** — 按标签分组，每条带位置（文件:行 / 章节 / 图层）。
3. **三栏签收**
   - `阻断项` — 退出码 2 的项，或 C1–C4 被违反。**必须为 0 才能进入人工终审。**
   - `风险项` — 闸门 0 但推演有隐患的项。
   - `待人拍板项` — 只有人能决定的（能不能发、要不要改口径、要不要重做）。

报告顶部固定写 `防偽編號`：`sha256(被审文件字节)[:16]` + 闸门版本。同一份文件、同一套闸门，任何人复跑应得同一编号。

---

### 靶标身份与证据留痕（v1.1.1）

两条硬要求，比判据本身更容易出事：

1. **夹具不得冒用交付物文件名。** 一律以 `fixture_` 前缀命名，并在文件头写明"合成、非真实交付物"。同名不同物会让复核方拿真文件比对，得出的"正则误读"结论其实是靶标被替换。
2. **裁决必须能自证来源。** `detail.evidence` 为每个身份位记录 `line` 与 `excerpt`；出现"这个值从哪抽的"争议时，先看 `evidence`，不要先改正则。

## 4.5 规则层：单一事实源

判据不再写在散文里，也不写在脚本常量里，而是写进 `rules.yaml`：

```bash
python3 scripts/gate_rules.py --target deliverable.html --stage dev
python3 scripts/gate_rules.py --target deliverable.html --stage release --report 回执.md
python3 scripts/gate_report.py 回执.md --target deliverable.html
```

- **生成侧**读同一份 `rules.yaml` 当"写之前别做什么"的清单（软约束）。
- **闸门侧**由 `gate_rules.py` 执行同一份文件（硬拦截）。
- **CI** 用 `tests/run_rules.py` 校验每条规则至少有一个用例按 id 引用；缺用例即失败。

两条硬性工程约定：
1. **锚点取值，绝不全文盲扫**。每条规则声明允许读取的身份位（`filename / title / brand / footer`）。正文里的 `ODbL 1.0`、数据集 vintage、URL 里的数字因此不会误伤。
2. **分阶段裁决**。`on_fail: {dev: warn, release: block}`。"合规待定"在 dev 只告警，在 release 才阻断；否则日常提交全被拦死。

### 静态不可证 ≠ 通过（v1.2.0）

红队在真实 v0.4 上抓到三类"脚本绿灯、字节没读到"，规则层据此收紧：

1. **键名引号必须兼容。** JSON 双引号键（`"terms": "pending"`）与 JS 无引号键（`terms: "pending"`）都要命中；正则要求键后紧跟冒号，避免误伤 URL query。
2. **运行时填充的槽位不得静默跳过。** 静态 HTML 为空、由 JS `tr(...)`/`fetch` 填充的身份位，静态闸门无法证明其值；release 下判 `IDENTITY_SLOT_UNVERIFIED`，必须补浏览器渲染回执。槽位在静态与渲染 DOM 中都不存在时判 `absent`，与"动态未解析"分开报告。
3. **默认首屏不能只搜一个常量名。** 无 `DEFAULT_VIEW` 时，解析无 hash 分支的 `tab/reading` 信号与 `rules.yaml` 基线比对；静态读不到且无渲染回执时，release 判 `DEFAULT_VIEW_UNVERIFIED`，不许 warn 放行。

渲染回执生产与校验：

```bash
# 1) 探针无 hash 打开，产出事实回执 + 手机/桌面截图
python3 scripts/render_probe.py --target deliverable.html \
  --json-out receipts/render.json --shots-dir receipts/shots
# 2) 闸门带回执裁决（sha 必须等于当前文件，旧回执判 STALE）
python3 scripts/gate_rules.py --target deliverable.html --stage release \
  --rendered-report receipts/render.json
```

`render_probe.py` 只采集事实（slots / activeNav / panels / timing / 截图），不做发布裁决；基线在 `rules.yaml` 由人维护、随 PR 变更。带 hash 打开的回执不能证明"默认首屏"，判 `RENDERED_REPORT_NOT_DEFAULT`。

## 5. 必须停手的情形

- 闸门返回 `1`（环境错）却没修就继续 → 停。
- 被审文件与基线无法确定谁新 → 停，问人，不要凭体积/时间/印象推断。
- 需要把"通过"写成"验收合格" → 停，这是 C1。
- 发现凭证命中，想"看一眼是不是真的" → 停，那是回显。
- 交付物是截图，却想用读字节的结论下判断 → 停，换标签。

---

## 6. 已知盲区（诚实清单，不修就别吹）

1. **G1 只认已知模式**。自制格式的密钥（如 32 位随机串、私有前缀）抓不到；base64 段需 ≥40 字符才解码，短串漏。
2. **G2 的 JS 判据是启发式**。"报错落在最后一行"会被判为截断，理论上可能误伤"最后一行本来就有语法错"的文件——误伤方向是"多报阻断"，不是"漏报"。
3. **G2 不判内容真伪**。48 章变 12 章、图注被删，完整性闸门一律 PASS。
4. **G4 只比顶层声明**。同一套声明内部被重写，G4 看不出；它判的是"代次关系"，不是"改得好不好"。
5. **无 node 时退化**。JS 只做括号/引号配平，截断识别能力下降，报告里必须写降级。
6. **G3 不做单位换算**。百分比与小数混用需调用方自己对齐 `--as-percent`。

---

## 7. 真值口径

- 闸门版本：`VERSION`
- 判据与被修过的洞：`CHANGELOG.md`
- 每道闸门的参数与反例：`references/gates.md`
- 回归用例：`tests/run_all.py`（48 项，含 v1.0.0 的四个已知洞）
- CI：`.github/workflows/crg-gate.yml`（每次 PR 跑全套并把 JSON 回执贴到 PR）

改判据要同时改 `tests/`；只改脚本不改用例，视为未验证。
