# CHANGELOG

判据一经改动，必须同时改 `tests/run_all.py`。只改脚本不改用例的版本，不发布。

---

## 1.2.0 · 2026-12-16

气隙红队在断网沙箱对 PR #5 实跑，抓出三处"脚本说 PASS、真实字节没读到"。全部先用真实 v0.4（sha256 `ebf59e8b…efb9d`）复现，再修。

### 修复（P0）
- **合规闸门漏扫双引号 JSON 键**：旧正则只认 `terms:`，不认 `"terms":`，真实 v0.4 的 52 条 `"terms": "pending"` 全部漏扫放行。新正则兼容可选引号键（`"terms"` / `terms` / `'terms'`），且要求键后紧跟冒号，URL query 的 `?terms=` 不误匹配。真实文件复跑：`rc=2，52 field(s) still ['pending'] at release`。
- **身份槽位空转**：`#brand`/`#title`/`#foot` 静态为空、由 JS `tr(...)` 运行时填充时，旧逻辑静默跳过空槽位。现在静态空 → 查 JS 赋值源（字面量 / 动态调用 / 缺失）；动态不可证或缺失在 release 判 `IDENTITY_SLOT_UNVERIFIED`，须补 `--rendered-report`；`absent` 与 `dynamic-unresolved` 文案分开。
- **默认首屏空转**：旧逻辑只搜 `DEFAULT_VIEW` 字面量，搜不到仅 warn。现在：① 解析无 hash 分支 `if(!location.hash…){tab=N;reading=true}` 与 `rules.yaml` 基线比对，矛盾即 `DEFAULT_VIEW_MOVED_STATIC`（dev/release 均阻断）；② 静态不可证时 release 判 `DEFAULT_VIEW_UNVERIFIED`，不再 warn 放行；③ 渲染回执支持 `tab/reading/activeNav` 与基线比对（`DEFAULT_VIEW_MOVED_RENDERED`），带 hash 打开的回执判 `RENDERED_REPORT_NOT_DEFAULT`。

### 新增
- `scripts/render_probe.py`：Chromium 无 hash 打开目标，采集 `slots / activeNav / panels / timing` 并截手机+桌面图，产出 `--rendered-report` JSON；探针只采事实，不裁决。
- 4 个回归夹具（双引号键、动态身份槽、无 DEFAULT_VIEW 分支漂移、数据驱动不可证）+ 17 项用例；`run_rules.py` 25 → 42 项，`run_all.py` 维持 48/48。
- `receipts/real-v0.4-render.json`：真实 v0.4 无 hash 渲染回执（不入仓截图二进制）。

### 真机验证（人工看图，非空白判读）
- 手机 390×844 与桌面 1440×900 首屏均为「信仰故事 · 01 一场没办成的婚礼」，导航「信仰故事」高亮（`class=on`），与 STATE 裁决一致；手机六按钮两行三列无溢出，桌面三栏舒展；首屏 load 约 0.5–0.7s。
- 运行时 `document.title` 被改写为「暹罗之金 · 一场没办成的婚礼」；`footer#foot` 渲染后仍为空。

### 已知边界（不吹）
- `baseline.national_church.tab=0` 是按红队陈述的暂记，须用 GIS v0.2 渲染回执复核；`active_nav_contains` 仅适用默认中文 UI，English 模式另立基线。
- GIS v0.3 原件缺失（第三附件实为 CDIS v0.1），三代对照未完成；45 张内嵌图的长滚动性能未逐张压测，仅测首屏。

---

## 1.1.1 · 2026-12-16

气隙红队指出"实测输出 title=v0.3，而原文 title 无版本号"。核查结论：正则没有误读，是**夹具冒用了真实交付物的文件名**，红队拿真文件比对同一名字，自然对不上。同名不同物，属靶标标识伪造。

### 修正
- 全部夹具改名加 `fixture_` 前缀，文件头加合成声明注释；`tests` 增断言"夹具名不得冒充交付物"
- `gate_rules.py` 每条裁决新增 `detail.evidence`：四个身份位逐一记录 `line` 与 `excerpt`，裁决能自证从哪一行抽的
- 新增 `receipts/`：`run_all.json`、`run_rules.json`、`gate_rules_{dev,release}.json`、`MANIFEST.json`（各文件 sha256）+ `SELF-REPORT.md`（过 `gate_report.py`）
- 合规字段字符集放宽为 `[A-Za-z0-9.-]{1,30}`（`CC-BY-4.0` 以前匹配不上）
- `gate_report.py` 机器证据判据接受引用 `*.json` 回执

---

## 1.1.0 · 2026-12-16

把判据从散文搬进 `rules.yaml`，三处派生：生成侧清单、闸门执行、CI 覆盖率。

### 新增
- `rules.yaml`：四条规则，字段含 `stage`、`on_fail{dev,release}`、`anchors`、`cases`。
- `scripts/gate_rules.py`：通用规则引擎。`--stage dev|release` 决定待定项是告警还是阻断。
- `scripts/gate_report.py`：报告 lint。无防偽編號 / 无退出码 = 未审；出现"能发、可以发布、通过验收"= 越权放行；sha 对不上 = `STALE_RECEIPT`。
- `fixtures/rules/`：四类漂移夹具 + 一个截断切片（只用于完整性闸门）。
- `tests/run_rules.py`：24 项，含覆盖率契约（规则无用例即失败）。

### 红队复核后收紧的三处
1. **锚点取值**：只读 filename/title/brand/footer 四个身份位，不做全文件扫。正文里的 `ODbL 1.0`、vintage、URL 数字不误伤（有专门用例）。
2. **分阶段**：`on_fail` 拆 `dev` / `release`。`COMPLIANCE-PENDING` 在 dev 只 warn，release 才 block。
3. **防旧回执洗白**：`RECEIPT-FRESHNESS` 与 `gate_report.py` 都把回执里的 sha 与目标实时 sha 比对，不符即 `STALE_RECEIPT`。

### 夹具口径
完整结构夹具用于默认态与合规断言；截断切片单独用于 `gate_integrity.py`，不混用——否则前置完整性闸门先挂，测不到后面的断言。

## 1.0.1 · 2026-12-16

### 修掉的三处 P0

**P0-1 代次失明** — 上一版对任何文件都只问"有错吗"，不问"这是第几代"。实测：一份 2,789,730 B 的旧代次 HTML 在 G1、G2 上全 PASS。
- 新增 `scripts/gate_provenance.py`：指纹（bytes / sha256 / `<title>` / 头部版本串 / 顶层声明集 / 内嵌图数 / 内嵌音频数），`--against` 判 `SAME / AHEAD / SUPERSEDED / DIVERGED / INCOMPARABLE`，`--expect-version` 钉版本串。
- 口径：只比**顶层**声明，不比局部变量（局部名淹没信号）；体积只作 `SUPERSEDED` 的辅助条件，**不作唯一判据**。

**P0-2 截断假通过** — 上一版只查标签平衡。<html> 标签齐、JS 断在引号中间的文件返回 0；`.js` / `.md` / `.csv` 的截断完全不查。
- HTML：逐 `<script>` 块交 `node --check`；**编译错误落在文件最后一行即判截断**（这一条是补的，因为 `const a = 'abc` 报的是 `Invalid or unexpected token`，不含"end of input"字样）。
- 非末行语法错只记 `warning`，避免把"写错"误判为"截断"。
- `.js`/`.md`（围栏奇偶）/`.csv`（列数）/`.json`/`.py` 全覆盖。
- 新增 `data:` 内嵌图校验（webp 声明长度 vs 实际长度、png IEND、jpeg EOI）。

**P0-3 凭证可绕过** — 令牌被内联标签切碎（`<p>ghp_<b>123…</b></p>`）返回 0；base64 包裹的令牌返回 0。
- 四通道归一化：`raw` / `tagmerged`（去标签且**不插空格**，使碎片重新拼合）/ `unescaped`（实体解码）/ `b64`（≥40 字符段解码后再扫）。
- 新增 `gho_`、`xox[baprs]-` 规则；命中只报 rule+location+channel，**不回显片段与长度**。

### 修掉的四处 P1

| 项 | 上一版 | 本版 |
|---|---|---|
| `csv-sum` 静默跳过空值 | 3 行只加 2 行仍 PASS | 报 `rows_total/counted/skipped`，有跳过即 MISMATCH（`--allow-empty` 豁免） |
| SHA-256 锁一位前缀即视为锁定 | `expected:"e"` 返回 0 | `MIN_LOCK_PREFIX = 8`，不足即 rc=1 拒用 |
| 无加权汇总复算 | 只能算单比率 | 新增 `agg`：`Σnum/Σden` |
| `json-sum` 缺 `--index` 对 list 抛 TypeError | 崩溃 | 语义与报错修好 |

### 其它

- 新增 `scripts/run_all_gates.py`：一次跑完四道闸门并出单一 JSON 回执（CI 与人共用同一组合顺序，避免"第二本账"）。
- 新增 `action.yml`（composite action）与 `.github/workflows/crg-gate.yml`（PR 自动跑 + 回执贴评论）。
- `tests/run_all.py`：48 项，含上表每一条洞的反例，标记为 `regression:`。
- `references/gates.md` 新增；`SKILL.md` 宪制扩到四道闸门并写明"跳过必须写明，沉默跳过=假通过"。

### 已知盲区（本版未解决，别当已解决）

1. G1 只认已知模式，自制格式密钥抓不到。
2. G2 的"末行报错即截断"是启发式，误伤方向是"多报阻断"。
3. G2 不判内容真伪（章节被删仍 PASS）。
4. G4 只比顶层声明，同声明内的重写看不出。
5. 无 `node` 时 JS 判据退化，必须在回执里声明。

---

## 1.0.0 · 交付原样（未发布）

上游交付的压缩包。自带一份含 `ALL_TESTS_PASSED` 的自测日志，但同一段日志里出现 `NameError: name 'sys' is not defined`——说明该自测未真实执行。
外部复跑结果：G1 对纯文本、Office、大文件可用；G2 对尾部 `...` 截断可用；G3 `ratio` 可用。其余见上文 P0/P1。

**本版不复刻 1.0.0 的任何声明**，只记录其行为，供追溯。
