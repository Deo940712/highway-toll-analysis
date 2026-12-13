"""C 步驟六之二：調價優先順序 → 方案 A／B／C 模擬 → 敏感度 → 公平指標 → 圖表。
先執行 10 產生輸入：python -I scripts/10_sim_inputs.py
執行：python -I scripts/11_simulation.py   （結果寫到 outputs/tables/C_*.csv、outputs/figures/C_fig*.png）
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")   # Windows 主控台預設 cp950，印不出部分符號
from simlib import config as C, model as sim, charts  # noqa: E402

C.TABLE_DIR.mkdir(parents=True, exist_ok=True)
d, provisional = sim.load_inputs()
note = "、".join(provisional)            # 圖上標示「初步結果：暫定…」；B 交件後自動消失
base, seg, bott, cal = d["baseline"], d["segments"], d["bottlenecks"], d["calibration"]
cases = sim.elasticity_cases(d["elasticity"])
mid_name = list(cases)[len(cases) // 2]
mid = cases[mid_name]
print(f"路段 {seg.segment_id.nunique()} 段｜瓶頸 {len(bott)} 格｜" + (f"⚠ 使用{note}" if note else "使用 B 的瓶頸表與彈性"))


def out(df, name):
    df.to_csv(C.TABLE_DIR / f"C_{name}.csv", index=False, encoding="utf-8-sig")   # utf-8-sig：Excel 直接開不亂碼


# 1. 基準檢核與 BPR 擬合
cell = sim.cells(base, seg)
a, b, r2 = sim.calibrate_bpr(cell)
print(f"BPR 參數 α={a}, β={b}, R²={r2}")
rev_base = (base.merge(seg[["segment_id", "direction", "length_km"]], on=["segment_id", "direction"])
            .assign(x=lambda x: x.volume * x.vehicle_type.map(C.RATES) * x.length_km * x.day_type.map(C.DAYS_PER_YEAR))
            .x.sum() * C.REVENUE_FACTOR)
check = {
    "分析路段數": seg.segment_id.nunique(),
    "瓶頸時段格數": len(bott),
    "暫定項目": note or "無",
    "收入係數（實收÷牌價收入）": C.REVENUE_FACTOR,
    "分析路段年化延車公里÷報表國1國3": round(cal["sim_vkt_roads"] / cal["report_vkt_roads"], 3),
    "分析路段基準年收入_億元": round(rev_base / 1e8, 2),
    "分析路段收入占實收": round(rev_base / cal["actual_revenue"], 3),
    "BPR_alpha": a, "BPR_beta": b, "BPR_R2": r2,
}

# 2. 優先順序與權重敏感度（用中間彈性情境）
prio = sim.priority(cell, bott, mid)
out(prio, "01_調價優先順序")
out(sim.weight_sensitivity(cell, bott, mid), "02_權重敏感度")

# 3. 方案 A、B（路段層級），每個彈性情境各跑一次
summ, fair, prof = [], [], {}
for sc in ["A", "B"]:
    pchg = sim.price_changes(sc, cell, bott, prio)
    for name, el in cases.items():
        df, cc = sim.simulate(base, seg, pchg, el, a, b)
        summ.append(sim.summarize(df, cc, f"方案{sc}", name))
        fair.append(sim.fairness_vehicle(df, f"方案{sc}", name))
        if name == mid_name:
            prof[sc] = cc
    print(f"方案{sc} 完成")

# 4. 方案 C：每車每日累計里程（車輛日，由報表 071 推估分布）
units = sim.c_units(d)
days_c = cal["toll_days"]
model_rev = sim.c_base_revenue(units, days_c)   # 現行制度下的模型收入（未校正）
c_factor = cal["actual_revenue"] / model_rev
check["方案C模型收入÷實收"] = round(model_rev / cal["actual_revenue"], 3)
check["方案C收入校正係數"] = round(c_factor, 4)
dist, c_k = [], {}
for label, neutral in C.C_VARIANTS.items():
    k = sim.solve_c_rate_factor(units, mid) if neutral else 1.0
    c_k[label] = k
    check[f"{label}費率倍數"] = k
    for name, el in cases.items():
        s_, g = sim.simulate_c(units, el, label, name, k, days_c, c_factor)
        summ.append(s_)
        dist.append(g)
    print(f"{label}：每公里費率 × {k}")

pd.Series(check).rename("值").rename_axis("項目").reset_index().pipe(out, "00_基準檢核")
summary = pd.DataFrame(summ)
out(summary, "03_情境比較表")
fair = pd.concat(fair)
out(fair, "04_公平_各車種負擔")
dist = pd.concat(dist)
out(dist, "05_公平_方案C各里程負擔")

# 5. 圖表（C_fig1–8）
src = "資料：高公局 TDCS（113 年 5–6 月）、電子收費統計報表（113 年）；本組模擬"
charts.range_bars(summary, "收入變化率", "方案A、B：國1、國3 分析路段通行費收入變化", src, "相對現行收入（%）",
                  "C_fig1_收入變化_AB.png", note, only=["方案A", "方案B"])
charts.range_bars(summary, "加價時段流量變化率", "加價時段的流量變化", src, "相對現行（%）",
                  "C_fig2_加價時段流量變化.png", note, only=["方案A", "方案B"])
summary["加價時段車速變化"] = summary.加價時段平均車速_方案 - summary.加價時段平均車速_現行
charts.range_bars(summary, "加價時段車速變化", "加價時段的平均車速變化", src, "km/h",
                  "C_fig3_加價時段車速變化.png", note, pct=False, only=["方案A", "方案B"])
top = prio.iloc[0]
key = (top.segment_id, top.direction, top.day_type)
profiles = {"現行": prof["A"].set_index(sim.GRP).loc[key].sort_values("hour").vc0.values}
for sc in ["A", "B"]:
    profiles[f"方案{sc}"] = prof[sc].set_index(sim.GRP).loc[key].sort_values("hour").vc1.values
charts.hourly_profile(profiles, f"優先第一名路段：{top.segment_id} {top.direction}（{top.day_type}）",
                      f"各時段 v/c，{mid_name}", "C_fig4_首要路段時段剖面.png", note)
charts.priority_bars(prio, 15, "C_fig5_調價優先順序.png", note)
charts.grouped_bars(fair[fair.彈性情境 == mid_name], "車種", ["方案A", "方案B"], "負擔變化率",
                    "各車種每車公里負擔變化", f"{src}；{mid_name}", "相對現行（%）",
                    "C_fig6_各車種負擔.png", note)
ks = "、".join(f"{l} 費率 ×{k}" for l, k in c_k.items())
charts.grouped_bars(dist[dist.彈性情境 == mid_name], "距離", list(C.C_VARIANTS), "平均增加",
                    "方案C：依每車每日累計里程的通行費變化",
                    f"免費里程 {C.FREE_KM}→{C.C_NEW_FREE_KM} 公里；{ks}；{mid_name}",
                    "元／車／日（各車種加權平均）", "C_fig7_方案C里程負擔.png", note, pct=False)
charts.range_bars(summary, "收入變化率", f"方案C：免費里程 {C.FREE_KM}→{C.C_NEW_FREE_KM} 公里的全網收入變化",
                  "資料：電子收費統計報表 113 年表 071 推估每車每日里程；本組模擬", "相對現行收入（%）",
                  "C_fig8_收入變化_C.png", note, only=list(C.C_VARIANTS))

pd.set_option("display.width", 220, "display.max_columns", 20)
print(pd.Series(check).to_string())
print(summary.drop(columns="加價時段車速變化").to_string(index=False))
print(f"\n表格：{C.TABLE_DIR}（C_*.csv）\n圖表：{C.FIG_DIR}（C_fig*.png）")
