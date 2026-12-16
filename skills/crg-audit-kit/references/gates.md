# 四道闸门 · 参数、判据、反例

> 编号空间：本篇的 `G1–G5` 是审核闸门，引用时写 `audit:G2`。仓库里 `G0–G3`（数据/生成/校验/端侧）属另一套编号，不要混引。

> 这份文件是闸门的"说明书"，不是闸门本身。判据以 `scripts/*.py` 为准；本文件与脚本冲突时，脚本赢，并应开 PR 修正本文。

---

## G1 · 凭证硬闸门 `gate_g1_secrets.py`

**拦什么**：交付物里夹带的密钥、令牌、私钥头。

| 规则名 | 模式 |
|---|---|
| `GITHUB_CLASSIC_PAT` | `ghp_` + 20 位以上 |
| `GITHUB_FINE_GRAINED_PAT` | `github_pat_` |
| `GITHUB_SERVER_TOKEN` / `GITHUB_OAUTH_TOKEN` | `ghs_` / `gho_` |
| `OPENAI_OR_API_SK` | `sk-` + 20 位以上 |
| `AWS_ACCESS_KEY_ID` | `AKIA` + 16 位 |
| `SLACK_TOKEN` | `xox[baprs]-` |
| `PRIVATE_KEY_HEADER` | `-----BEGIN … PRIVATE KEY-----` |

**四个扫描通道**（同一段文本过四遍，任一遍命中即阻断）：

1. `raw` — 原始字节。
2. `tagmerged` — 去掉 HTML 标签，**不插空格**。这样 `<p>ghp_<b>123456…</b></p>` 这类被标签切碎的令牌会被重新拼合。
3. `unescaped` — HTML 实体解码后（`&#103;hp_…`）。
4. `b64` — ≥40 字符的 base64 段解码后二次扫（单段上限 8MB）。

**Office 文件**：`.docx/.xlsx/.pptx` 当 zip 解包，扫 `word/*.xml`、`xl/*.xml`、`ppt/*.xml`、`[Content_Types].xml`。

**输出纪律**：命中只报 `rule + location + channel`。**绝不回显命中片段、不报长度、不报偏移。** 这是 C2 与安全的下限，不是风格问题。

**参数**：`files…`（可多个）、`--quiet`（只打失败）。

**反例（必须阻断）**：标签切碎令牌、base64 包裹令牌、`.docx` 内的令牌、2.7MB 大文件里夹一个令牌。
**正例（必须放行）**：本包自己的脚本（含正则字面量）不得误报——这一条是防"闸门自己把闸门拦了"。

---

## G2 · 完整性与截断 `gate_integrity.py`

**拦什么**：文件断在半句还带着"交付"的外壳。

| 类型 | 判据 |
|---|---|
| HTML | 必须有 `</html>`；`<script>`/`<style>` 配平；每个 script 块交给 `node --check` 编译 |
| JS 截断 | 编译错误落在**最后一行**（或报 `Unexpected end of input` / `Unterminated …`）→ 判截断 |
| JS 其他语法错 | 非末行语法错 → 只记 `warning`（`--strict` 才升级为失败），避免把"写错"误判成"截断" |
| `.js` | `node --check`，无 node 时退化为括号/引号配平，并在报告里写明降级 |
| `.json` | `json.loads` |
| `.py` | `ast.parse` |
| `.md` | 代码围栏必须偶数闭合；EOF 必须换行 |
| `.csv` | 每行列数 == 表头列数 |
| 内嵌图 | `data:image/webp` 校验 RIFF+WEBP magic 且声明长度 == 实际长度；png 查 IEND；jpeg 查 EOI |
| 文本尾部 | 以 `...`、`…`、裸 `…` 收尾 → 视为截断 |

**G5 基线锁**：`--sha256-lock manifest.json`，manifest 形如 `{"path/to/file.html": "<hex 前缀>"}`。
前缀 **少于 8 字符一律拒绝执行（rc=1）**。一个字符的"锁"是把所有文件都锁成同一个，等于没有锁。

**参数**：`files…`、`--sha256-lock`、`--skip-images`、`--strict`。

**反例**：`<html><body><script>const a = 'abc</script></body></html>`（标签平衡但字符串断）→ 必须阻断。
这是 v1.0.0 放过的那一类，现在由"错误位置在末行"兜住。

---

## G3 · 独立算术复算 `gate_arithmetic.py`

**拦什么**：报告里的数字与 artifact 里的原始数字对不上。

| 子命令 | 用途 | 关键点 |
|---|---|---|
| `ratio` | 单比率 `num/den == reported` | `--as-percent`、`--tol`（默认 0.05） |
| `agg` | 加权汇总 `Σnum/Σden == reported` | 这正是"多府合并出席率"的口径；不许先算各府比率再平均 |
| `csv-sum` | CSV 某列加总 | **有空白格即判 MISMATCH**（除非 `--allow-empty`），并报 `rows_total/rows_counted/rows_skipped` |
| `json-sum` | 汇总项 vs 子项之和 | `--index` 用于 list 内取第 n 项；`--exclude` 剔除元数据键 |

**为什么 `csv-sum` 默认不容忍空白**：v1.0.0 静默跳过空值，3 行文件只加 2 行却报 PASS。少算一行等于改了分母，而分母是结论的一半。

**反例**：`10/100` 报成 `15%`；把 `Σnum/Σden = 7.15%` 写成各府算术平均 `4.26%`。

---

## G4 · 代次闸门 `gate_provenance.py`（v1.0.1 新增）

**拦什么**：在一份**旧代次**的产物上开绿灯。

这是四道闸门里唯一不看"对不对"、只看"新不新"的一道。它存在的原因很具体：G1–G3 全绿的一份 2.79MB 旧版 HTML，在 v1.0.0 眼里是完美交付物。

**指纹**：字节数、sha256、`<title>`、头部版本串、**顶层** `const/let/var` 声明集合、内嵌图数、内嵌音频数。

**判定**（`--against baseline`）：

| 状态 | 条件 | rc |
|---|---|---|
| `SAME` | sha256 相同 | 0 |
| `AHEAD` | 基线声明集是目标的真子集（目标有新增，未丢任何项） | 0 |
| `SUPERSEDED` | 目标声明集是真子集且更小 | 2 |
| `DIVERGED` | 双方各缺对方有的项（两条编辑线） | 2 |
| `INCOMPARABLE` | 双方都没有顶层声明（不是代码文档） | 0 |

`--expect-version 0.5`：头部版本串里没有 `0.5` 则 rc=2，用来钉"这次交付必须是 v0.5"。

**口径纪律**：只比顶层声明，不比局部变量名（局部名会淹没信号）；不比字节数定新旧（体积受图片编码影响，用户已驳过这条）。字节数只作为 `SUPERSEDED` 的辅助条件，不作唯一判据。

**必须写进报告**：baseline 的路径与 sha256。没有 baseline 摘要的"代次结论"不算证据（C3）。

---

## 退出码总表

| 码 | 含义 | 后续动作 |
|---|---|---|
| 0 | 未抓出问题 | 进下一道闸门，或进人工终审 |
| 2 | 阻断 | 记入"阻断项"，不得进人工终审 |
| 1 | 用法/环境错 | 修环境后重跑；**不得视为通过** |
