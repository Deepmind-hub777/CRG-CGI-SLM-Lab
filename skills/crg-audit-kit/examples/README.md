# 最小样例 · 可直接跑

四个样例覆盖四条路径：干净放行、截断阻断、算术对账、代次阻断。

```bash
cd crg-audit-kit

# 1) 干净交付 → clean（rc 0）
python3 scripts/run_all_gates.py --files examples/clean.html \
  --arith "ratio --num 54896 --den 5450332 --reported 1.01 --as-percent"

# 2) 截断交付 → blocked（rc 2，G2 命中）
python3 scripts/run_all_gates.py --files examples/truncated.html

# 3) 代次更旧 → blocked（rc 2，G4 命中 SUPERSEDED）
python3 scripts/run_all_gates.py --files examples/provenance_older.html \
  --baseline examples/provenance_base.html

# 4) 加权汇总（Σnum/Σden，不是各府平均）
python3 scripts/gate_arithmetic.py agg examples/regions.csv \
  --num-col attenders --den-col population --expected 3.44 --as-percent
```

| 样例 | 期望 | 由哪道闸门定 |
|---|---|---|
| `clean.html` | `clean` / rc 0 | 四道闸门全 0（G4 未指派基线，记 `skipped`） |
| `truncated.html` | `blocked` / rc 2 | G2：`const rows = [[73550, 1728242];` 不闭合，JS 不编译 |
| `provenance_older.html` | `blocked` / rc 2 | G4：缺 `beta`、`gamma`，判 `SUPERSEDED` |
| `regions.csv` | rc 0 | G3 `agg`：`(73550+173657)/(1728242+5450332) = 3.44%` |

**注意 `truncated.html` 是标签平衡的。** 上一版对这种文件返回 0；现在它必须在 G2 上阻断。这条样例就是用来看住那个洞的。
