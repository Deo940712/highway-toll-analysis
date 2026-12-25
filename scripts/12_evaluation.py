"""E 步驟七：方案評估比較程式（收入底線、交通效益、外溢風險、公平負擔與試辦路段篩選）。

輸入（僅讀取既有分析輸出，不更動 data/raw/ 與 data/processed/）：
    outputs/tables/C_00_基準檢核.csv
    outputs/tables/C_01_調價優先順序.csv
    outputs/tables/C_03_情境比較表.csv
    outputs/tables/C_04_公平_各車種負擔.csv
    outputs/tables/C_05_公平_方案C各里程負擔.csv
    outputs/tables/B_segment_clusters.csv
    outputs/tables/B_shift_capacity.csv
    outputs/tables/eda_annual_indicators.csv

輸出：
    outputs/tables/E_01_方案收入底線檢核.csv
    outputs/tables/E_02_方案綜合評估比較表.csv
    outputs/tables/E_03_優先試辦路段清單.csv
    outputs/tables/E_04_公平_各車種負擔比較.csv
    outputs/tables/E_05_公平_方案C里程負擔比較.csv
    outputs/tables/E_06_試辦成效指標與退場門檻表.csv
    outputs/figures/E_fig1_方案多維度評估總覽.png
    outputs/figures/E_fig2_試辦與閉環校正流程圖.png

執行方式（在專案根目錄）：
    python -I scripts/12_evaluation.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
TABLE_DIR = ROOT / "outputs" / "tables"
FIG_DIR = ROOT / "outputs" / "figures"

# 與 C（scripts/simlib/charts.py）一致的視覺風格與配色
COL = {
    "現行": "#8a8a8a",
    "方案A": "#257de0",
    "方案B": "#f47230",
    "方案C-增收": "#00b894",
    "方案C-中立": "#7fd8c4",
}
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
ALERT_RED = "#c0392b"
OK_GREEN = "#1e8449"

plt.rcParams.update({
    "font.sans-serif": [
        "Noto Sans CJK TC",
        "Microsoft JhengHei",
        "PingFang TC",
        "Heiti TC",
        "Arial Unicode MS",
        "DejaVu Sans",
    ],
    "axes.unicode_minus": False,
    "font.size": 10.5,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT2,
    "xtick.color": TEXT2,
    "ytick.color": TEXT2,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": GRID,
    "axes.axisbelow": True,
    "figure.dpi": 100,
    "savefig.dpi": 200,
    "savefig.bbox": "tight",
})

SCHEME_ORDER = ["方案A", "方案B", "方案C-增收", "方案C-中立"]
A_TOP_N = 20


def save_csv(df: pd.DataFrame, filename: str) -> Path:
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLE_DIR / filename
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def load_tables() -> dict[str, pd.DataFrame]:
    required = {
        "c00": "C_00_基準檢核.csv",
        "c01": "C_01_調價優先順序.csv",
        "c03": "C_03_情境比較表.csv",
        "c04": "C_04_公平_各車種負擔.csv",
        "c05": "C_05_公平_方案C各里程負擔.csv",
        "b_cluster": "B_segment_clusters.csv",
        "b_shift": "B_shift_capacity.csv",
        "eda_annual": "eda_annual_indicators.csv",
    }
    data = {}
    for key, fname in required.items():
        path = TABLE_DIR / fname
        if not path.exists():
            raise FileNotFoundError(f"找不到必要輸入檔：{path}（請先執行 A/B/C 程式）")
        data[key] = pd.read_csv(path, encoding="utf-8-sig")
    return data


def identify_elasticity_names(c03: pd.DataFrame) -> tuple[str, str, str]:
    """回傳 (上限名稱, 主情境名稱, 下限名稱)。"""
    names = list(c03["彈性情境"].drop_duplicates())
    mid = next((n for n in names if "估計值" in n), names[len(names) // 2])
    hi = next((n for n in names if "上限" in n), names[0])
    lo = next((n for n in names if "下限" in n), names[-1])
    return hi, mid, lo


def build_revenue_floor_check(
    c00: pd.DataFrame,
    c03: pd.DataFrame,
    eda_annual: pd.DataFrame,
    mid_case: str,
) -> pd.DataFrame:
    c00_map = dict(zip(c00["項目"], c00["值"]))
    ab_base_rev = float(c00_map["分析路段基準年收入_億元"])
    # 方案 C 以 113 年全網實收為基準
    c_base_rev = float(
        eda_annual.loc[eda_annual["年度(民國)"] == 113, "通行費收入(億元)"].iloc[0]
    )

    rows = []
    for sc in SCHEME_ORDER:
        sub = c03[c03["方案"] == sc]
        mid_row = sub[sub["彈性情境"] == mid_case].iloc[0]
        is_c = sc.startswith("方案C")
        base_rev = c_base_rev if is_c else ab_base_rev
        base_label = "全網實收（113年）" if is_c else "國1、國3分析路段（占全網90%）"

        mid_rev = float(mid_row["年收入_億元"])
        mid_chg = float(mid_row["收入變化率"])
        if pd.notna(mid_row.get("年增收_億元")):
            mid_diff = float(mid_row["年增收_億元"])
        else:
            mid_diff = round(mid_rev - base_rev, 2)

        min_chg = float(sub["收入變化率"].min())
        max_chg = float(sub["收入變化率"].max())

        if sc == "方案C-中立":
            pass_floor = "條件通過（設計中立）"
            verdict = "收入中立（設計值，三組彈性均在 ±0.2 億元內）"
            action = "以費率 ×0.844 維持總收入不變，惟須處理短途負擔增加之公平配套"
        elif min_chg >= 0:
            pass_floor = "通過"
            if sc == "方案A":
                verdict = "通過（三組彈性皆小幅增收，符合底線）"
                action = "無財務缺口，適合作為第一階段優先試辦方案"
            else:
                verdict = "通過（財務增收效果最大，每年約增 41.9～46.9 億元）"
                action = "具高度財務挹注潛力，但政治與短途公平衝擊高，須搭配通勤配套"
        else:
            pass_floor = "未通過"
            verdict = f"未通過（三組彈性皆低於現況，主情境年減約 {abs(mid_diff):.2f} 億元）"
            action = "須先縮小離峰回饋（如 -20% 調為 -10%）、縮短回饋時段或提高連假加價幅度"

        rows.append({
            "方案": sc,
            "收入比較基準": base_label,
            "基準年收入_億元": round(base_rev, 2),
            "主情境_年收入_億元": round(mid_rev, 2),
            "主情境_年增減_億元": round(mid_diff, 2),
            "主情境_收入變化率": round(mid_chg, 4),
            "最差情境_收入變化率": round(min_chg, 4),
            "最佳情境_收入變化率": round(max_chg, 4),
            "收入底線檢核": pass_floor,
            "檢核判定說明": verdict,
            "實務處理建議": action,
        })

    return pd.DataFrame(rows)


def fmt_pct(v: float, digits: int = 2) -> str:
    if abs(v) < 10 ** (-(digits + 3)):
        return f"0.{'0' * digits}%"
    return f"{v * 100:+.{digits}f}%"


def build_comprehensive_comparison(
    c03: pd.DataFrame,
    c04: pd.DataFrame,
    c05: pd.DataFrame,
    rev_check: pd.DataFrame,
    hi_case: str,
    mid_case: str,
    lo_case: str,
) -> pd.DataFrame:
    rev_map = rev_check.set_index("方案")
    rows = []

    for sc in SCHEME_ORDER:
        sub = c03[c03["方案"] == sc]
        r_mid = sub[sub["彈性情境"] == mid_case].iloc[0]
        r_hi = sub[sub["彈性情境"] == hi_case].iloc[0]
        r_lo = sub[sub["彈性情境"] == lo_case].iloc[0]
        rv = rev_map.loc[sc]

        rev_range_str = (
            f"{fmt_pct(rv['主情境_收入變化率'])} "
            f"({fmt_pct(rv['最差情境_收入變化率'])}～{fmt_pct(rv['最佳情境_收入變化率'])})"
        )

        # 交通面指標（僅 A、B 有路段車速與流量模擬）
        if pd.notna(r_mid["加價時段流量變化率"]):
            flow_str = (
                f"{fmt_pct(r_mid['加價時段流量變化率'], 1)} "
                f"({fmt_pct(r_hi['加價時段流量變化率'], 1)}～{fmt_pct(r_lo['加價時段流量變化率'], 1)})"
            )
            spd0 = float(r_mid["加價時段平均車速_現行"])
            spd_mid = float(r_mid["加價時段平均車速_方案"])
            spd_lo = float(r_lo["加價時段平均車速_方案"])
            spd_str = (
                f"{spd0:.1f}→{spd_mid:.1f} (+{spd_mid - spd0:.1f}, "
                f"最高 {spd_lo:.1f})"
            )
            all_bn_str = (
                f"{fmt_pct(r_mid['瓶頸時段流量變化率'], 2)} "
                f"({fmt_pct(r_hi['瓶頸時段流量變化率'], 2)}～{fmt_pct(r_lo['瓶頸時段流量變化率'], 2)})"
            )
            vc0 = int(r_mid["vc超過0.9格數_現行"])
            vc_mid = int(r_mid["vc超過0.9格數_方案"])
            vc_lo = int(r_lo["vc超過0.9格數_方案"])
            vc_str = f"{vc0}→{vc_mid} (減{vc0 - vc_mid}格; 最多減{vc0 - vc_lo}格)"
            unit = "車次/日"
        else:
            flow_str = "—（車輛日層級模擬）"
            spd_str = "—（未模擬路段車速）"
            all_bn_str = "—"
            vc_str = "—"
            unit = "車輛日/日"

        div_mid = int(round(float(r_mid["每日改道或取消車次"])))
        div_hi = int(round(float(r_hi["每日改道或取消車次"])))
        div_lo = int(round(float(r_lo["每日改道或取消車次"])))
        div_str = f"{div_mid:,} {unit} ({div_hi:,}～{div_lo:,})"

        # 外溢風險與公平負擔摘要（由 C_04 / C_05 自動計算）
        if sc in ("方案A", "方案B"):
            f_sub = c04[(c04["方案"] == sc) & (c04["彈性情境"] == mid_case)]
            max_idx = f_sub["負擔變化率"].abs().idxmax()
            max_row = f_sub.loc[max_idx]
            min_idx = f_sub["負擔變化率"].abs().idxmin()
            min_row = f_sub.loc[min_idx]
            max_abs_pct = abs(float(max_row["負擔變化率"])) * 100
            cap_str = "0.3%" if max_abs_pct <= 0.3 else "0.35%"
            fair_str = (
                f"各車種均在 {cap_str} 內；變動最大為{max_row['車種']}({fmt_pct(max_row['負擔變化率'])})、"
                f"最小為{min_row['車種']}({fmt_pct(min_row['負擔變化率'])})"
            )
            if sc == "方案A":
                spillover = "中低（集中於北部 20 個平日早晚尖峰格，須監測鄰近省道回堵）"
                positioning = "【首選試辦】通過收入底線、聚焦有承接空間之平日瓶頸，宜先行小規模試辦並校正彈性"
            else:
                spillover = "低～中（連假 27/74 瓶頸前後無承接空間，加價移峰效果受限）"
                positioning = "【修正後中長期評估】現行參數未過收入底線，須縮小離峰回饋至約 -10% 後再評估"
        else:
            d_sub = c05[(c05["方案"] == sc) & (c05["彈性情境"] == mid_case)].set_index("距離")
            g1020 = d_sub.loc["10–20"]
            g2050 = d_sub.loc["20–50"]
            g200 = d_sub.loc[">200"]
            pct_2050 = g2050["平均增加"] / g2050["平均通行費_現行"]
            pct_200 = g200["平均增加"] / g200["平均通行費_現行"]
            n_1020 = int(round(float(g1020["每日數量_現行"])))
            fair_str = (
                f"10–20km({n_1020:,}車輛日/日)由免費變{g1020['平均通行費_方案']:.1f}元；"
                f"20–50km {g2050['平均增加']:+.1f}元({fmt_pct(pct_2050, 1)})；"
                f">200km {g200['平均增加']:+.1f}元({fmt_pct(pct_200, 1)})"
            )
            if sc == "方案C-增收":
                spillover = "中高（每日約 9,309 車輛日改道或取消，約占 0.6%，集中在短途平面道路）"
                positioning = "【財務政策選項】年增收 45.9 億元最強，但短途負擔比例衝擊大，須搭配通勤月票或地方溝通"
            else:
                spillover = "中（每日約 4,993 車輛日改道或取消，負擔由長途移轉至短途）"
                positioning = "【費率結構調整選項】總收入不變、嘉惠百公里以上長途用路人，但短途反彈風險高"

        rows.append({
            "方案": sc,
            "收入底線檢核": rv["收入底線檢核"],
            "年收入變化_主情境與範圍": rev_range_str,
            "主情境_年增減_億元": rv["主情境_年增減_億元"],
            "加價時段流量變化_主情境與範圍": flow_str,
            "加價時段車速_kmh_現行至方案": spd_str,
            "全瓶頸時段流量變化_主情境與範圍": all_bn_str,
            "vc超過0.9格數變化": vc_str,
            "每日改道或取消_主情境與範圍": div_str,
            "替代路線外溢風險": spillover,
            "公平負擔關鍵影響": fair_str,
            "綜合推動定位": positioning,
        })

    return pd.DataFrame(rows)


def parse_c_segment(seg_id: str) -> tuple[str, float, float]:
    """將 C 的 segment_id（如 '國1 364.0–359.0K'）拆為 (road, km_from, km_to)。"""
    m = re.match(r"^(國\d+)\s+([\d.]+)[–-]([\d.]+)K$", seg_id.strip())
    if not m:
        raise ValueError(f"無法解析 segment_id：{seg_id}")
    return m.group(1), float(m.group(2)), float(m.group(3))


def build_pilot_corridors(
    c01: pd.DataFrame,
    b_cluster: pd.DataFrame,
    b_shift: pd.DataFrame,
) -> pd.DataFrame:
    top20 = c01.nsmallest(A_TOP_N, "rank").copy()
    parsed = top20["segment_id"].apply(parse_c_segment)
    top20["road"] = [p[0] for p in parsed]
    top20["km_from"] = [p[1] for p in parsed]
    top20["km_to"] = [p[2] for p in parsed]

    # 與 B_segment_clusters.csv 精準合併
    b_cl = b_cluster[["seg", "road", "direction", "km_from", "km_to", "cluster", "label"]].copy()
    merged = top20.merge(b_cl, on=["road", "direction", "km_from", "km_to"], how="left")
    if merged["seg"].isna().any():
        missing = merged.loc[merged["seg"].isna(), "segment_id"].unique().tolist()
        raise ValueError(f"有優先路段無法對照到 B_segment_clusters.csv：{missing}")

    # 再合併 B_shift_capacity.csv（依 seg, day_type）
    b_sh = b_shift[[
        "seg", "day_type", "peak_vc", "shoulder_hours",
        "shoulder_vc", "room_share_of_peak", "shift_feasible",
    ]].copy()
    merged = merged.merge(b_sh, on=["seg", "day_type"], how="left")

    # 依路段彙整（對應第九章表 9-2 的 11 個路段）
    rows = []
    for (seg_id, direction, day_type), grp in merged.groupby(
        ["segment_id", "direction", "day_type"], sort=False
    ):
        g0 = grp.iloc[0]
        hours = sorted(grp["hour"].astype(int).tolist())
        hours_str = "、".join(f"{h}時" for h in hours)
        km_lo = min(float(g0["km_from"]), float(g0["km_to"]))
        km_hi = max(float(g0["km_from"]), float(g0["km_to"]))
        road = g0["road"]

        # 核心試辦走廊分類（承接第九章 9.9 建議：北部國1南下 2.9–15.3K、北部國3北上 20.1–39.4K）
        if road == "國1" and direction == "南下" and km_hi <= 16.0:
            corridor = "北部國1南下早尖峰走廊（2.9–15.3K）"
            tier = "第一階段核心試辦"
        elif road == "國3" and direction == "北上" and 20.0 <= km_lo and km_hi <= 40.0:
            corridor = "北部國3北上早尖峰走廊（20.1–39.4K）"
            tier = "第一階段核心試辦"
        elif road == "國3" and direction == "南下" and 30.0 <= km_lo and km_hi <= 34.0:
            corridor = "北部國3南下通勤路段（30.1–33.7K）"
            tier = "第二階段擴充觀察"
        elif road == "國1" and direction == "北上" and km_hi <= 50.0:
            corridor = "桃園北上通勤路段（46.7–49.2K）"
            tier = "第二階段擴充觀察"
        elif road == "國1" and direction == "北上" and 90.0 <= km_lo <= 100.0:
            corridor = "新竹北上晚尖峰路段（92.8–95.6K）"
            tier = "第二階段擴充觀察"
        else:
            corridor = "南部高雄北上早尖峰路段（359.0–364.0K）"
            tier = "第二階段區域示範"

        cluster = g0["cluster"]
        cluster_note = (
            "僅單一尖峰壅塞、前後承接佳（適合點狀加價）"
            if cluster == "順暢型"
            else ("典型北部平日通勤瓶頸" if cluster == "平日尖峰型" else "平日與連假均有壅塞，平日可優先測試")
        )

        rows.append({
            "最高優先名次": int(grp["rank"].min()),
            "含優先格數": len(grp),
            "路段編號_C": seg_id,
            "路段里程_B": g0["label"],
            "方向": direction,
            "日別": day_type,
            "建議加價時段": hours_str,
            "最高壅塞重現率": round(float(grp["recurrence"].max()), 3),
            "替代時段承接比例": round(float(g0["spare"]), 3),
            "B_替代承接判定": g0["shift_feasible"],
            "B_尖峰vc": round(float(g0["peak_vc"]), 3) if pd.notna(g0["peak_vc"]) else None,
            "B_鄰近時段vc": round(float(g0["shoulder_vc"]), 3) if pd.notna(g0["shoulder_vc"]) else None,
            "B_可承接鄰近時段": g0["shoulder_hours"],
            "第七章分群": cluster,
            "分群與優先順序說明": cluster_note,
            "走廊歸屬": corridor,
            "建議試辦階段": tier,
        })

    out_df = pd.DataFrame(rows).sort_values("最高優先名次").reset_index(drop=True)
    return out_df


def build_fairness_vehicle(c04: pd.DataFrame, mid_case: str) -> pd.DataFrame:
    rows = []
    veh_order = ["小客車", "小貨車", "大客車", "大貨車", "聯結車"]
    for v in veh_order:
        sub_v = c04[c04["車種"] == v]
        base_burden = float(sub_v["每車公里負擔_現行"].iloc[0])
        row = {"車種": v, "現行_元每車公里": base_burden}
        for sc in ("方案A", "方案B"):
            s = sub_v[sub_v["方案"] == sc]
            m = s[s["彈性情境"] == mid_case].iloc[0]
            row[f"{sc}_主情境_元每車公里"] = float(m["每車公里負擔_方案"])
            row[f"{sc}_主情境_變化率"] = round(float(m["負擔變化率"]), 4)
            row[f"{sc}_彈性區間_變化率"] = (
                f"{fmt_pct(s['負擔變化率'].min())}～{fmt_pct(s['負擔變化率'].max())}"
            )
        rows.append(row)
    return pd.DataFrame(rows)


def build_fairness_c_distance(c05: pd.DataFrame, mid_case: str) -> pd.DataFrame:
    sub = c05[c05["彈性情境"] == mid_case].copy()
    c_inc = sub[sub["方案"] == "方案C-增收"].set_index("距離")
    c_neu = sub[sub["方案"] == "方案C-中立"].set_index("距離")
    dist_order = ["0–10", "10–20", "20–50", "50–100", "100–200", ">200"]
    total_days = float(c_inc["每日數量_現行"].sum())

    rows = []
    for d in dist_order:
        r_inc = c_inc.loc[d]
        r_neu = c_neu.loc[d]
        n0 = float(r_inc["每日數量_現行"])
        toll0 = float(r_inc["平均通行費_現行"])
        inc_toll = float(r_inc["平均通行費_方案"])
        inc_diff = float(r_inc["平均增加"])
        neu_toll = float(r_neu["平均通行費_方案"])
        neu_diff = float(r_neu["平均增加"])

        inc_pct = (
            "由免費轉付費" if (toll0 == 0 and inc_diff > 0)
            else ("維持免費" if toll0 == 0 else fmt_pct(inc_diff / toll0, 1))
        )
        neu_pct = (
            "由免費轉付費" if (toll0 == 0 and neu_diff > 0)
            else ("維持免費" if toll0 == 0 else fmt_pct(neu_diff / toll0, 1))
        )

        rows.append({
            "每車每日累計里程_km": d,
            "現行每日車輛日數": int(round(n0)),
            "占總車輛日比例": round(n0 / total_days, 4),
            "現行平均通行費_元": round(toll0, 2),
            "C增收_平均通行費_元": round(inc_toll, 2),
            "C增收_每日增減_元": round(inc_diff, 2),
            "C增收_負擔增減幅度": inc_pct,
            "C中立_平均通行費_元": round(neu_toll, 2),
            "C中立_每日增減_元": round(neu_diff, 2),
            "C中立_負擔增減幅度": neu_pct,
        })

    return pd.DataFrame(rows)


def build_pilot_kpis(c03: pd.DataFrame, c04: pd.DataFrame, mid_case: str, lo_case: str) -> pd.DataFrame:
    """依據方案 A 模擬結果建立試辦成效指標、監測頻率與退場門檻表。"""
    a_mid = c03[(c03["方案"] == "方案A") & (c03["彈性情境"] == mid_case)].iloc[0]
    a_lo = c03[(c03["方案"] == "方案A") & (c03["彈性情境"] == lo_case)].iloc[0]
    spd0 = float(a_mid["加價時段平均車速_現行"])
    spd_mid = float(a_mid["加價時段平均車速_方案"])
    spd_lo = float(a_lo["加價時段平均車速_方案"])
    div_mid = int(round(float(a_mid["每日改道或取消車次"])))
    div_lo = int(round(float(a_lo["每日改道或取消車次"])))
    fair = c04[(c04["方案"] == "方案A") & (c04["彈性情境"] == mid_case)]
    fair_max = fair.loc[fair["負擔變化率"].idxmax()]

    rows = [
        {
            "評估構面": "財務底線",
            "成效指標": "試辦走廊月度通行費總收入變化率",
            "模擬預期目標_方案A": f"{fmt_pct(a_mid['收入變化率'])}（年增約 +0.3 億元）",
            "資料來源與監測頻率": "高公局 ETC 帳務報表／每月檢核",
            "預警與調整條件": "單月較去年同期（排除天候與連假干擾）減幅介於 0%～-1% → 檢視費率與免徵規則",
            "退場條件": "連續 2 個月收入低於基準水準（< 0%）且非外部景氣因素所致 → 暫停或退場",
        },
        {
            "評估構面": "交通改善（流量）",
            "成效指標": "加價時段門架交通量變化率（對照非試辦相鄰路段 DID）",
            "模擬預期目標_方案A": f"{fmt_pct(a_mid['加價時段流量變化率'], 1)}（彈性範圍 0%～{fmt_pct(a_lo['加價時段流量變化率'], 1)}）",
            "資料來源與監測頻率": "TDCS M03A 5 分鐘門架流量／每雙週檢核",
            "預警與調整條件": "試辦 4 週後減幅 < 2% → 檢討加價幅度或提前公告移峰誘因；並更新實測彈性",
            "退場條件": "試辦滿 3 個月流量降幅仍無統計顯著改善（< 1%）→ 評估終止試辦",
        },
        {
            "評估構面": "交通改善（車速）",
            "成效指標": "加價時段主線平均旅行速率（km/h）",
            "模擬預期目標_方案A": f"{spd0:.1f} → {spd_mid:.1f} km/h（+{spd_mid - spd0:.1f}，上限 +{spd_lo - spd0:.1f} km/h）",
            "資料來源與監測頻率": "TDCS M05A 路段車速／每雙週檢核",
            "預警與調整條件": "平均車速改善未達 +1.0 km/h → 檢查上游交織與匝道儀控配合情形",
            "退場條件": "試辦路段平均車速反較基準下降 > 2 km/h → 立即檢討並啟動退場",
        },
        {
            "評估構面": "時段移轉承接",
            "成效指標": "加價前後 2 小時（鄰近離峰時段）流量容量比 v/c",
            "模擬預期目標_方案A": "移轉後鄰近時段維持 v/c ≤ 0.90（避免二次瓶頸）",
            "資料來源與監測頻率": "TDCS M03A／M05A／每雙週檢核",
            "預警與調整條件": "任一鄰近時段連續 2 週 v/c > 0.90 或車速 < 60 km/h → 微調加價起迄時段（如由 7–8 時延至 7–9 時）",
            "退場條件": "造成前後時段全面惡化且調整時段仍無法緩解 → 縮減試辦路段或退場",
        },
        {
            "評估構面": "替代道路外溢",
            "成效指標": "平行省道／市區聯絡道（如台1、台3、環東等）尖峰速率與回堵長度",
            "模擬預期目標_方案A": f"估計每日改道或取消約 {div_mid:,} 車次（上限 {div_lo:,} 車次）",
            "資料來源與監測頻率": "地方交通局路況與公路局省道 VD／每週監測",
            "預警與調整條件": "主要替代省道尖峰速率下降 15%～25% → 與地方政府協調號誌時制並調降加價幅度（如 +50% → +30%）",
            "退場條件": "替代道路連續 2 週速率下降逾 25% 或引發嚴重市區回堵與民怨 → 立即暫停試辦",
        },
        {
            "評估構面": "用路公平與民意",
            "成效指標": "各車種負擔變動（尤其國道客運大客車）與陳情件數",
            "模擬預期目標_方案A": f"各車種每車公里平均負擔增幅 ≤ {fair_max['負擔變化率'] * 100:.2f}%（{fair_max['車種']}最高）",
            "資料來源與監測頻率": "高公局 1968 客服與交通部民意信箱／每月彙整",
            "預警與調整條件": "大客車營運成本爭議升溫 → 研議國道客運尖峰豁免加價或維持原費率以鼓勵公共運輸",
            "退場條件": "重大社會爭議或立法院決議要求檢討 → 依程序辦理公告退場",
        },
    ]
    return pd.DataFrame(rows)


def plot_evaluation_overview(
    c03: pd.DataFrame,
    hi_case: str,
    mid_case: str,
    lo_case: str,
) -> Path:
    """圖 E_fig1：四方案財務底線、交通車速改善與外溢規模三合一總覽圖。"""
    fig, axes = plt.subplots(1, 3, figsize=(14.2, 4.7))
    plt.subplots_adjust(wspace=0.28, top=0.80, bottom=0.18)

    # --- Panel 1: 收入變化率與 0% 底線 ---
    ax = axes[0]
    x = list(range(len(SCHEME_ORDER)))
    for i, sc in enumerate(SCHEME_ORDER):
        sub = c03[c03["方案"] == sc]
        mid_v = float(sub[sub["彈性情境"] == mid_case]["收入變化率"].iloc[0]) * 100
        lo_v = float(sub["收入變化率"].min()) * 100
        hi_v = float(sub["收入變化率"].max()) * 100
        ax.bar(i, mid_v, width=0.55, color=COL[sc], alpha=0.92, zorder=3)
        ax.plot([i, i], [lo_v, hi_v], color=TEXT, lw=1.6, zorder=4)
        ax.plot([i - 0.09, i + 0.09], [lo_v, lo_v], color=TEXT, lw=1.4, zorder=4)
        ax.plot([i - 0.09, i + 0.09], [hi_v, hi_v], color=TEXT, lw=1.4, zorder=4)
        # 標籤
        offset = 0.8 if mid_v >= 0 else -1.6
        tag = "0.00%" if abs(mid_v) < 0.005 else f"{mid_v:+.2f}%"
        if sc == "方案B":
            tag += "\n(未過底線)"
        ax.text(
            i,
            (hi_v if mid_v >= 0 else lo_v) + offset,
            tag,
            ha="center",
            va="bottom" if mid_v >= 0 else "top",
            fontsize=8.8,
            fontweight="bold" if sc in ("方案A", "方案B") else "normal",
            color=ALERT_RED if sc == "方案B" else TEXT,
        )

    ax.axhline(0, color=ALERT_RED, ls="--", lw=1.4, zorder=2, label="收入底線 (0%)")
    ax.set_xticks(x)
    ax.set_xticklabels(["方案A\n尖峰加價", "方案B\n離峰+連假", "方案C\n增收版", "方案C\n中立版"], fontsize=9.2)
    ax.set_ylabel("年收入變化率（%）")
    ax.set_ylim(-4.5, 22.5)
    ax.set_title("(a) 財務底線檢核", loc="left", fontsize=11.5, fontweight="bold", color=TEXT, pad=8)
    ax.legend(loc="upper left", frameon=False, fontsize=8.8)

    # --- Panel 2: 方案 A、B 加價時段車速改善 ---
    ax = axes[1]
    ab = ["方案A", "方案B"]
    for i, sc in enumerate(ab):
        sub = c03[c03["方案"] == sc]
        r_mid = sub[sub["彈性情境"] == mid_case].iloc[0]
        r_hi = sub[sub["彈性情境"] == hi_case].iloc[0]
        r_lo = sub[sub["彈性情境"] == lo_case].iloc[0]
        dv_mid = float(r_mid["加價時段平均車速_方案"] - r_mid["加價時段平均車速_現行"])
        dv_hi = float(r_hi["加價時段平均車速_方案"] - r_hi["加價時段平均車速_現行"])
        dv_lo = float(r_lo["加價時段平均車速_方案"] - r_lo["加價時段平均車速_現行"])
        ax.bar(i, dv_mid, width=0.45, color=COL[sc], alpha=0.92, zorder=3)
        ax.plot([i, i], [dv_hi, dv_lo], color=TEXT, lw=1.6, zorder=4)
        ax.plot([i - 0.08, i + 0.08], [dv_hi, dv_hi], color=TEXT, lw=1.4, zorder=4)
        ax.plot([i - 0.08, i + 0.08], [dv_lo, dv_lo], color=TEXT, lw=1.4, zorder=4)
        ax.text(
            i,
            dv_lo + 0.25,
            f"主情境 +{dv_mid:.1f}\n(範圍 0～+{dv_lo:.1f})",
            ha="center",
            va="bottom",
            fontsize=8.8,
            color=TEXT,
        )

    ax.set_xticks([0, 1])
    ax.set_xticklabels(["方案A\n(基準 34.0 km/h)", "方案B\n(基準 49.6 km/h)"], fontsize=9.2)
    ax.set_ylabel("加價時段平均車速改善（km/h）")
    ax.set_ylim(0, 8.6)
    ax.set_title("(b) 交通效益（加價時段車速）", loc="left", fontsize=11.5, fontweight="bold", color=TEXT, pad=8)
    ax.text(
        0.5,
        0.93,
        "註：方案 C 為車輛日層級模型，未模擬路段車速",
        transform=ax.transAxes,
        ha="center",
        va="top",
        fontsize=8.3,
        color=TEXT2,
    )

    # --- Panel 3: 每日改道或取消車次／車輛日（外溢影響） ---
    ax = axes[2]
    for i, sc in enumerate(SCHEME_ORDER):
        sub = c03[c03["方案"] == sc]
        v_mid = float(sub[sub["彈性情境"] == mid_case]["每日改道或取消車次"].iloc[0]) / 1000.0
        v_hi = float(sub["每日改道或取消車次"].min()) / 1000.0
        v_lo = float(sub["每日改道或取消車次"].max()) / 1000.0
        ax.bar(i, v_mid, width=0.55, color=COL[sc], alpha=0.92, zorder=3)
        ax.plot([i, i], [v_hi, v_lo], color=TEXT, lw=1.6, zorder=4)
        ax.plot([i - 0.09, i + 0.09], [v_hi, v_hi], color=TEXT, lw=1.4, zorder=4)
        ax.plot([i - 0.09, i + 0.09], [v_lo, v_lo], color=TEXT, lw=1.4, zorder=4)
        ax.text(
            i,
            v_lo + 1.1,
            f"{v_mid:.1f}千\n(上限{v_lo:.1f}千)",
            ha="center",
            va="bottom",
            fontsize=8.3,
            color=TEXT,
        )

    ax.set_xticks(x)
    ax.set_xticklabels(["方案A\n(車次)", "方案B\n(車次)", "方案C增收\n(車輛日)", "方案C中立\n(車輛日)"], fontsize=8.8)
    ax.set_ylabel("每日改道或取消規模（千）")
    ax.set_ylim(0, 53)
    ax.set_title("(c) 外溢影響（改道或取消規模）", loc="left", fontsize=11.5, fontweight="bold", color=TEXT, pad=8)

    fig.suptitle(
        "差異化收費四方案多維度評估總覽（長條為主情境彈性 -0.1，細線為 0 至 -0.48 區間）",
        x=0.06,
        y=0.96,
        ha="left",
        fontsize=13.5,
        fontweight="bold",
        color=TEXT,
    )
    fig.text(
        0.06,
        0.02,
        "資料來源：outputs/tables/C_03_情境比較表.csv（方案 A、B 收入基準為分析路段 228.0 億元；方案 C 為 113 年全網實收 253.5 億元）",
        fontsize=8.8,
        color=TEXT2,
    )

    FIG_DIR.mkdir(parents=True, exist_ok=True)
    out_path = FIG_DIR / "E_fig1_方案多維度評估總覽.png"
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def plot_pilot_flowchart() -> Path:
    """圖 E_fig2：方案 A 試辦、監測與彈性閉環校正流程圖。"""
    fig, ax = plt.subplots(figsize=(12.2, 5.4))
    ax.set_xlim(0, 12.2)
    ax.set_ylim(0, 5.4)
    ax.axis("off")

    ax.text(
        0.2,
        5.05,
        "方案 A 試辦、監測與彈性校正閉環流程",
        fontsize=14,
        fontweight="bold",
        color=TEXT,
    )
    ax.text(
        0.2,
        4.72,
        "針對北部平日早尖峰核心走廊（國1 南下 2.9–15.3K、國3 北上 20.1–39.4K），以實測結果驗證並修正模型彈性",
        fontsize=9.8,
        color=TEXT2,
    )

    boxes = [
        (
            0.25,
            2.45,
            2.55,
            1.85,
            "#eaf2fc",
            COL["方案A"],
            "1. 法規檢核與事前準備",
            "• 核對《公路法》與徵收辦法\n• ETC 門架分時段費率設定\n• 試辦前至少 1 個月公告\n• 協調地方省道號誌配套",
        ),
        (
            3.25,
            2.45,
            2.55,
            1.85,
            "#eaf2fc",
            COL["方案A"],
            "2. 第一階段核心試辦",
            "• 範圍：北部平日早尖峰\n• 費率：加價 +50%\n• 期程：3～6 個月\n• 同步記錄對照組路段",
        ),
        (
            6.25,
            2.45,
            2.55,
            1.85,
            "#e8f8f4",
            COL["方案C-增收"],
            "3. 定期監測四大指標",
            "• 財務：月度收入不低於現況\n• 交通：流量降幅、車速\n• 承接：前後2小時 v/c <= 0.9\n• 外溢：省道速率與民意",
        ),
        (
            9.25,
            2.45,
            2.65,
            1.85,
            "#fef2ec",
            COL["方案B"],
            "4. 達標判定與調整／退場",
            "• 達標 → 擴大第二階段路段\n• 省道降速15–25% → 調降加價\n• 連2月減收或嚴重回堵\n  → 啟動公告退場機制",
        ),
    ]

    for x, y, w, h, fc, ec, title, body in boxes:
        patch = FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.08,rounding_size=0.14",
            facecolor=fc,
            edgecolor=ec,
            linewidth=1.8,
        )
        ax.add_patch(patch)
        ax.text(x + 0.14, y + h - 0.30, title, fontsize=10.5, fontweight="bold", color=TEXT)
        ax.text(x + 0.14, y + h - 0.56, body, fontsize=8.8, color=TEXT, va="top", linespacing=1.48)

    # 主流程向右箭頭
    for x_start, x_end in [(2.88, 3.17), (5.88, 6.17), (8.88, 9.17)]:
        arr = FancyArrowPatch(
            (x_start, 3.38),
            (x_end, 3.38),
            arrowstyle="-|>,head_length=7,head_width=4.5",
            color=TEXT2,
            linewidth=1.8,
        )
        ax.add_patch(arr)

    # 下方閉環回饋框（回頭校正彈性）
    fb_x, fb_y, fb_w, fb_h = 2.2, 0.50, 7.8, 1.15
    fb_patch = FancyBboxPatch(
        (fb_x, fb_y),
        fb_w,
        fb_h,
        boxstyle="round,pad=0.08,rounding_size=0.14",
        facecolor="#f5f5f5",
        edgecolor=TEXT,
        linewidth=1.6,
        linestyle="--",
    )
    ax.add_patch(fb_patch)
    ax.text(
        fb_x + fb_w / 2,
        fb_y + fb_h - 0.30,
        "閉環校正：以試辦實測 DID 結果更新價格彈性（修正目前 -0.10 之估計區間）",
        ha="center",
        fontsize=10.2,
        fontweight="bold",
        color=TEXT,
    )
    ax.text(
        fb_x + fb_w / 2,
        fb_y + 0.30,
        "將真實通勤彈性回輸至 C 之模擬模型（scripts/10–11）→ 重新最佳化下一階段調價幅度與試辦時段",
        ha="center",
        fontsize=8.6,
        color=TEXT2,
    )

    # 箭頭：從 Stage 3/4 連回閉環框，再由閉環框向上回到 Stage 2
    arr_down = FancyArrowPatch(
        (7.52, 2.36),
        (7.52, 1.75),
        arrowstyle="-|>,head_length=7,head_width=4.5",
        color=TEXT,
        linewidth=1.6,
        linestyle="--",
    )
    ax.add_patch(arr_down)
    ax.text(7.65, 2.04, "實測數據", fontsize=8.5, color=TEXT2, va="center")

    arr_down2 = FancyArrowPatch(
        (10.58, 2.36),
        (10.12, 1.08),
        connectionstyle="arc3,rad=-0.20",
        arrowstyle="-|>,head_length=7,head_width=4.5",
        color=TEXT,
        linewidth=1.6,
        linestyle="--",
    )
    ax.add_patch(arr_down2)
    ax.text(10.65, 1.72, "調整/檢討回饋", fontsize=8.5, color=TEXT2, va="center")

    arr_back = FancyArrowPatch(
        (4.52, 1.75),
        (4.52, 2.36),
        arrowstyle="-|>,head_length=7,head_width=4.5",
        color=COL["方案A"],
        linewidth=2.0,
    )
    ax.add_patch(arr_back)
    ax.text(4.65, 2.04, "更新彈性與費率", fontsize=8.5, fontweight="bold", color=COL["方案A"], va="center")

    FIG_DIR.mkdir(parents=True, exist_ok=True)
    out_path = FIG_DIR / "E_fig2_試辦與閉環校正流程圖.png"
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def main() -> None:
    data = load_tables()
    hi_case, mid_case, lo_case = identify_elasticity_names(data["c03"])
    print(f"讀取完成｜彈性情境：上限={hi_case}、主情境={mid_case}、下限={lo_case}")

    t1 = build_revenue_floor_check(data["c00"], data["c03"], data["eda_annual"], mid_case)
    t2 = build_comprehensive_comparison(
        data["c03"], data["c04"], data["c05"], t1, hi_case, mid_case, lo_case
    )
    t3 = build_pilot_corridors(data["c01"], data["b_cluster"], data["b_shift"])
    t4 = build_fairness_vehicle(data["c04"], mid_case)
    t5 = build_fairness_c_distance(data["c05"], mid_case)
    t6 = build_pilot_kpis(data["c03"], data["c04"], mid_case, lo_case)

    saved_tables = [
        save_csv(t1, "E_01_方案收入底線檢核.csv"),
        save_csv(t2, "E_02_方案綜合評估比較表.csv"),
        save_csv(t3, "E_03_優先試辦路段清單.csv"),
        save_csv(t4, "E_04_公平_各車種負擔比較.csv"),
        save_csv(t5, "E_05_公平_方案C里程負擔比較.csv"),
        save_csv(t6, "E_06_試辦成效指標與退場門檻表.csv"),
    ]
    saved_figs = [
        plot_evaluation_overview(data["c03"], hi_case, mid_case, lo_case),
        plot_pilot_flowchart(),
    ]

    pd.set_option("display.width", 220, "display.max_columns", 20)
    print("\n=== E_01 方案收入底線檢核 ===")
    print(
        t1[["方案", "基準年收入_億元", "主情境_年收入_億元", "主情境_年增減_億元", "主情境_收入變化率", "收入底線檢核"]]
        .to_string(index=False)
    )
    print("\n=== E_03 優先試辦路段清單（共 %d 路段，涵蓋前 %d 格）===" % (len(t3), int(t3["含優先格數"].sum())))
    print(
        t3[["最高優先名次", "路段編號_C", "方向", "建議加價時段", "替代時段承接比例", "第七章分群", "建議試辦階段"]]
        .to_string(index=False)
    )
    print("\n已輸出表格：")
    for p in saved_tables:
        print(f"  - {p.relative_to(ROOT)}")
    print("已輸出圖表：")
    for p in saved_figs:
        print(f"  - {p.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
