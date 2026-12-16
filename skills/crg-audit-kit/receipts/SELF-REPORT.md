# 规则层自检回执（机器产出，非人评）

**防偽編號：** `1998a9ad72a13c6d`（= 受检夹具 sha256 前 16 位）

- 受检目标：`fixtures/rules/fixture_CMI-GIS-003-v04-map-fix.html`
- 目标 sha256：`1998a9ad72a13c6dc4b01ed0017f783fe4d5315d3e4000abc48a3c8bbc5aca9c`
- 产出时间：2026-12-16T06:51Z 之后重跑，见 `MANIFEST.json.generated_at`
- 执行环境：Linux / Python 3.12.11

## 退出码

| 闸门 | 命令 | rc |
|---|---|---|
| run_all | `python3 tests/run_all.py` | rc=0（48/48） |
| run_rules | `python3 tests/run_rules.py` | rc=0（25/25） |
| RULES dev | `scripts/gate_rules.py --stage dev` | rc=0（警告态） |
| RULES release | `scripts/gate_rules.py --stage release` | rc=2（阻断） |

## 原始回执

- `receipts/run_all.json`
- `receipts/run_rules.json`
- `receipts/gate_rules_dev.json`
- `receipts/gate_rules_release.json`
- `receipts/MANIFEST.json`（上述各文件 sha256）

任一文件被改动即可用 `MANIFEST.json` 复算发现。

## 本回执不包含的内容

不含对"是否可交付"的判断。锚点证据见 `gate_rules_release.json` 的 `detail.evidence`，四个身份位各自记录 `line` 与 `excerpt`。裁决权不在脚本，也不在本回执。
