# 规则层自检回执 v1.2.0（机器产出，非人评）

**防偽編號：** `c5cc850a296e729e`（= 自测主夹具 `fixture_gis_v0.4_clean.html` sha256 前 16 位）

- 受检目标（lint 基准）：`fixtures/rules/fixture_gis_v0.4_clean.html`
- 目标 sha256：`c5cc850a296e729e`（全量见 `receipts/MANIFEST.json` 与运行时输出）
- 执行环境：Linux / Python 3.12.11 / Chromium `/usr/local/bin/chromium`
- 本轮触发：气隙红队对 PR #5 的复核，抓出双引号 JSON 键漏扫、动态槽位空转、默认首屏暗改三处。

## 退出码

| 闸门 | 命令 | rc |
|---|---|---|
| run_all | `python3 tests/run_all.py` | rc=0（48/48） |
| run_rules | `python3 tests/run_rules.py` | rc=0（42/42） |
| RULES dev（漂移夹具） | `gate_rules.py --stage dev` | rc=0（警告态） |
| RULES release（漂移夹具） | `gate_rules.py --stage release` | rc=2（阻断） |
| 真实 v0.4 · COMPLIANCE | `--only COMPLIANCE-PENDING --stage release` | rc=2（52 条 pending） |
| 真实 v0.4 · IDENTITY | `--only ID-VERSION-ANCHORS --rendered-report` | rc=2（footer 静态与渲染均空） |
| 真实 v0.4 · STATE | `--only STATE-DEFAULT-VIEW --rendered-report` | rc=2（无 hash 分支 tab=3，偏离基线 tab=0） |

## 原始回执

- `receipts/run_all.json`
- `receipts/run_rules.json`
- `receipts/gate_rules_dev.json`
- `receipts/gate_rules_release.json`
- `receipts/real-v0.4-render.json`（Chromium 无 hash 渲染回执：slots / activeNav / timing / sha256）
- `receipts/MANIFEST.json`（上述各文件 sha256；MANIFEST 不列自身）

## 真机画面（人工视觉复核，截图为本地审查产物，未入仓）

- 手机 390×844 与桌面 1440×900 首屏均为「信仰故事 · 01 一场没办成的婚礼」，导航高亮「信仰故事」（class=`on`），与 STATE 规则裁决一致。
- 手机端六枚导航按钮两行三列，故事大图与正文无溢出；桌面端三栏图文舒展。首屏 load 约 0.5–0.7s（file:// 内联资源，dom_images=4，其余图片懒加载/未入 DOM）。
- 运行时 `document.title` 被改写为「暹罗之金 · 一场没办成的婚礼」，与静态 `<title>` 不同；`footer#foot` 渲染后仍为空。

## 本回执不包含的内容

不含对"是否可对外发布"的判断。真实 v0.4 在 release 下被三条规则阻断（52 条 terms pending、footer 身份位缺失、默认首屏漂移），这是硬闸门的预期行为；放行签字权在人。截图与渲染回执只证明"脚本读到了什么、画面长什么样"，不替代数据源合规整改与 v0.3 三代对照。
