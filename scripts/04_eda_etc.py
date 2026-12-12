"""步驟三：電子收費報表探索性分析（年月趨勢）。

輸入  data/processed/etc_monthly.parquet、data/processed/etc_tidy.parquet
輸出  outputs/figures/A_fig*.png        報告第六章與簡報第 2 段用圖
      outputs/tables/eda_annual_indicators.csv  年度主要指標（延續期中表 5）
      outputs/tables/eda_monthly_113.csv        113 年各月短途占比（延續期中表 6）
      outputs/tables/eda_road_vkt.csv           各路線年度延車公里
      outputs/tables/eda_vehicle_revenue.csv    各車種年度通行費收入

路段 × 時段的交通基準與熱力圖由 05–07 產出。
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
FIG = ROOT / "outputs" / "figures"
TAB = ROOT / "outputs" / "tables"

# 配色：dataviz 參考色盤前三個類別色（三色以內兩兩可辨，含色盲模擬）
C1, C2, C3 = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

plt.rcParams.update({
    "font.family": ["Microsoft JhengHei", "Microsoft YaHei", "sans-serif"],
    "axes.unicode_minus": False, "font.size": 11, "axes.titlesize": 13, "axes.titleweight": "bold",
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.axisbelow": True, "figure.dpi": 150, "savefig.dpi": 200,
    "savefig.bbox": "tight", "text.color": INK, "legend.frameon": False,
})


def note(fig, text: str) -> None:
    fig.text(0.01, -0.02, text, fontsize=8.5, color=INK2, ha="left", va="top")


def save(fig, name: str) -> None:
    fig.savefig(FIG / name, facecolor="white")
    plt.close(fig)
    print("  圖：", name)


def main() -> int:
    FIG.mkdir(parents=True, exist_ok=True)
    m = pd.read_parquet(PROC / "etc_monthly.parquet")
    tidy = pd.read_parquet(PROC / "etc_tidy.parquet")
    tidy = tidy[~tidy["is_annual_detail"]]
    ann = m[m["is_annual"]].sort_values("year").copy()
    mon = m[~m["is_annual"]].sort_values(["year", "month"]).copy()
    mon["date"] = pd.to_datetime(dict(year=mon["year"], month=mon["month"], day=1))
    mon["days"] = mon["date"].dt.days_in_month
    mon["vkt_per_day"] = mon["vkt"] / mon["days"]
    src = "資料來源：交通部高速公路局電子收費公務統計報表（民國103–114年），本組整理。"

    # 107 年 10 月未達 20 公里車輛日數異常（見 etc_qc_checks.csv Q8），年度占比另算剔除該月的版本
    ANOMALY = {(2018, 10)}
    ok = ~mon.set_index(["year", "month"]).index.isin(list(ANOMALY))
    g = mon[ok].groupby("year")[["vehicle_days_toll_under20", "vehicle_days_toll"]].sum()
    adj = g["vehicle_days_toll_under20"] / g["vehicle_days_toll"]

    # ---------- 表：年度主要指標（延續期中表 5）----------
    t5 = pd.DataFrame({
        "年度(民國)": ann["roc_year"],
        "通行費收入(億元)": (ann["revenue"] / 1e8).round(1),
        "eTag用戶車輛占收入(%)": (ann["etag_share"] * 100).round(1),
        "延車公里(億車公里)": (ann["vkt"] / 1e8).round(1),
        "暫停收費期間占延車公里(%)": (ann["suspended_vkt_share"] * 100).round(1),
        "取消20公里免費天數(天)": ann["free20_cancel_days"].astype(int),
        "收費期間單日未達20公里車輛日占比(%)": (ann["toll_under20_vehday_share"] * 100).round(1),
        "收費期間單日未達20公里車輛日占比_剔除異常月(%)": (ann["year"].map(adj) * 100).round(1),
        "收費期間未達20公里延車公里占比(%)": (ann["toll_under20_vkt_share"] * 100).round(1),
        "收費期間每車輛日平均行駛(公里)": (ann["vkt_toll"] / ann["vehicle_days_toll"]).round(1),
        "每車公里平均收入(元)": ann["revenue_per_vkt"].round(3),
    })
    t5.to_csv(TAB / "eda_annual_indicators.csv", index=False, encoding="utf-8-sig")

    m113 = mon[mon["roc_year"] == 113]
    t6 = pd.DataFrame({
        "月份": m113["month"], "計程收費天數": m113["toll_days"].astype(int),
        "未取消20公里免費天數": m113["free20_days"].astype(int),
        "取消天數": m113["free20_cancel_days"].astype(int),
        "未達20公里車輛日占比(%)": (m113["toll_under20_vehday_share"] * 100).round(1),
        "占比÷未取消天數比例(%)": (m113["toll_under20_vehday_share"] / m113["free20_day_ratio"] * 100).round(1),
    })
    t6.to_csv(TAB / "eda_monthly_113.csv", index=False, encoding="utf-8-sig")

    # ---------- 圖 1：年度收入與延車公里（兩個面板，不用雙軸）----------
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
    x = ann["roc_year"].astype(int)
    for ax, col, scale, title, unit in [
        (axes[0], "revenue", 1e8, "通行費收入", "億元"),
        (axes[1], "vkt", 1e8, "延車公里", "億車公里"),
    ]:
        v = ann[col] / scale
        ax.bar(x, v, color=C1, width=0.62)
        ax.set_title(f"{title}（{unit}）", loc="left")
        ax.set_xticks(x)
        ax.set_xticklabels([str(i) for i in x], fontsize=9)
        ax.set_ylim(v.min() * 0.85, v.max() * 1.06)
        ax.grid(axis="x", visible=False)
        for i in [0, len(v) - 1]:
            ax.annotate(f"{v.iloc[i]:.1f}", (x.iloc[i], v.iloc[i]), ha="center", va="bottom",
                        xytext=(0, 3), textcoords="offset points", fontsize=9, color=INK)
        i110 = list(x).index(110)
        ax.annotate(f"{v.iloc[i110]:.1f}", (110, v.iloc[i110]), ha="center", va="bottom",
                    xytext=(0, 3), textcoords="offset points", fontsize=9, color=INK)
        ax.set_xlabel("年度（民國）")
    fig.suptitle("圖 A1　民國103–114年通行費收入與延車公里", x=0.01, ha="left", fontsize=13, fontweight="bold")
    note(fig, src + "　註：Y 軸未從 0 起算，以呈現年度變化。")
    fig.tight_layout()
    save(fig, "A_fig1_annual_revenue_vkt.png")

    # ---------- 圖 2：每月日均延車公里 ----------
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(mon["date"], mon["vkt_per_day"] / 1e6, color=C1, lw=2)
    roll = (mon["vkt_per_day"] / 1e6).rolling(12, center=True).mean()
    ax.plot(mon["date"], roll, color=INK2, lw=1.2, ls="--")
    ax.annotate("12個月移動平均", (mon["date"].iloc[-8], roll.iloc[-8]), xytext=(0, 12),
                textcoords="offset points", fontsize=9, color=INK2, ha="center")
    lo = mon.loc[mon["vkt_per_day"].idxmin()]
    ax.annotate(f"{int(lo.roc_year)}年{int(lo.month)}月 {lo.vkt_per_day/1e6:.1f}\n（三級警戒期間）",
                (lo["date"], lo["vkt_per_day"] / 1e6), xytext=(28, 18), textcoords="offset points",
                fontsize=9, arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8), va="center")
    ax.set_ylim(50, None)
    ax.set_title("圖 A2　每月日均延車公里（百萬車公里／日）", loc="left")
    ax.set_xlabel("")
    note(fig, src + "　日均 = 當月延車公里 ÷ 當月日曆天數。")
    fig.tight_layout()
    save(fig, "A_fig2_monthly_vkt_per_day.png")

    # ---------- 圖 3：年 × 月 季節熱力圖 ----------
    piv = mon.pivot(index="roc_year", columns="month", values="vkt_per_day") / 1e6
    fig, ax = plt.subplots(figsize=(10, 5.2))
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("blue", SEQ)
    im = ax.imshow(piv.values, cmap=cmap, aspect="auto")
    ax.set_xticks(range(12)); ax.set_xticklabels([f"{i}月" for i in range(1, 13)])
    ax.set_yticks(range(len(piv))); ax.set_yticklabels([f"{i}年" for i in piv.index])
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    vmid = np.nanmin(piv.values) + 0.35 * (np.nanmax(piv.values) - np.nanmin(piv.values))
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            v = piv.values[i, j]
            ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=8,
                    color="white" if v > vmid else INK)
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    cb.set_label("百萬車公里／日", color=INK2)
    cb.outline.set_visible(False)
    ax.set_title("圖 A3　各年各月日均延車公里", loc="left")
    note(fig, src)
    fig.tight_layout()
    save(fig, "A_fig3_seasonal_heatmap.png")

    # ---------- 圖 4：短途車輛日占比 vs 未取消20公里免費天數比例 ----------
    fig, ax = plt.subplots(figsize=(7.5, 5))
    d = mon.dropna(subset=["toll_under20_vehday_share", "free20_day_ratio"])
    bad = d["toll_under20_vehday_share"] > 0.45          # 107年10月原始報表異常（QC Q8）
    ax.scatter(d.loc[~bad, "free20_day_ratio"] * 100, d.loc[~bad, "toll_under20_vehday_share"] * 100,
               s=36, color=C1, edgecolor="white", linewidth=1, zorder=3)
    xx, yy = d.loc[~bad, "free20_day_ratio"] * 100, d.loc[~bad, "toll_under20_vehday_share"] * 100
    b, a = np.polyfit(xx, yy, 1)
    r = np.corrcoef(xx, yy)[0, 1]
    xs = np.linspace(xx.min(), 100, 50)
    ax.plot(xs, a + b * xs, color=INK2, lw=1.2, ls="--", zorder=2)
    ax.text(0.03, 0.95, f"每點為一個月；r = {r:.3f}，n = {len(xx)}（剔除107年10月）", transform=ax.transAxes, fontsize=9.5,
            color=INK, va="top")
    ax.set_ylim(20, 45)
    for _, rr in d[d["toll_under20_vehday_share"] > 0.45].iterrows():
        xv = rr["free20_day_ratio"] * 100
        ax.annotate(f"{int(rr.roc_year)}年{int(rr.month)}月 {rr.toll_under20_vehday_share*100:.1f}%\n（超出圖幅，原始報表異常）",
                    (xv, 45), xytext=(-12, -30), textcoords="offset points", ha="right", fontsize=9,
                    color=INK, arrowprops=dict(arrowstyle="->", color=C2, lw=1))
    ax.set_xlabel("當月未取消20公里免費天數 ÷ 計程收費天數（%）")
    ax.set_ylabel("收費期間單日未達20公里車輛日占比（%）")
    ax.set_title("圖 A4　短途車輛日占比與免費天數比例", loc="left")
    note(fig, src + "\n註：占比幾乎與「未取消免費天數比例」成正比，較可能反映統計口徑而非用路行為，待高公局確認。")
    fig.tight_layout()
    save(fig, "A_fig4_short_trip_vs_free_days.png")
    pd.DataFrame({"r_excl_10710": [r], "slope": [b], "intercept": [a], "n": [len(xx)]}) \
        .to_csv(TAB / "eda_short_trip_fit.csv", index=False, encoding="utf-8-sig")

    # ---------- 圖 5：各路線年度延車公里 ----------
    rv = tidy[(tidy["table_id"] == "252201050") & (tidy["month"] == 0) & (tidy["direction"] == "雙向") &
              (tidy["vehicle_major"] == "總計") & (tidy["road"] != "全線")]
    rv = rv.pivot_table(index="roc_year", columns="road", values="value", aggfunc="sum") / 1e8
    rv.to_csv(TAB / "eda_road_vkt.csv", encoding="utf-8-sig")
    groups = {"國1（含高架）": ["國1", "國1高架"], "國3（含國3甲）": ["國3", "國3甲"], "國5": ["國5"]}
    fig, ax = plt.subplots(figsize=(9, 4.2))
    for (lab, cols), col in zip(groups.items(), [C1, C2, C3]):
        y = rv[cols].sum(axis=1)
        ax.plot(rv.index, y, color=col, lw=2, marker="o", ms=5, mec="white", mew=1)
        ax.annotate(f"{lab} {y.iloc[-1]:.1f}", (rv.index[-1], y.iloc[-1]), xytext=(8, 0),
                    textcoords="offset points", va="center", fontsize=9.5, color=INK)
    share = rv[groups["國1（含高架）"]].sum(axis=1) / rv.sum(axis=1)
    ax.set_xticks(rv.index)
    ax.set_xlim(rv.index.min() - 0.3, rv.index.max() + 2.6)
    ax.set_title("圖 A5　各路線年度延車公里（億車公里）", loc="left")
    ax.set_xlabel("年度（民國）")
    note(fig, src + f"　國1（含高架）占全線延車公里 {share.min()*100:.1f}%–{share.max()*100:.1f}%。")
    fig.tight_layout()
    save(fig, "A_fig5_road_vkt.png")

    # ---------- 圖 6：各車種收入占比 ----------
    vr = ann[["roc_year", "revenue_小型車", "revenue_大型車", "revenue_聯結車", "revenue"]].copy()
    vr.to_csv(TAB / "eda_vehicle_revenue.csv", index=False, encoding="utf-8-sig")
    fig, ax = plt.subplots(figsize=(9, 4.2))
    bottom = np.zeros(len(vr))
    for col, lab, c in [("revenue_小型車", "小型車", C1), ("revenue_大型車", "大型車", C2), ("revenue_聯結車", "聯結車", C3)]:
        sh = (vr[col] / vr["revenue"] * 100).values
        ax.bar(vr["roc_year"], sh, bottom=bottom, color=c, width=0.66, label=lab, edgecolor="white", linewidth=1.5)
        ax.text(vr["roc_year"].iloc[-1] + 0.55, bottom[-1] + sh[-1] / 2, f"{lab} {sh[-1]:.1f}%",
                va="center", fontsize=9.5, color=INK)
        bottom += sh
    ax.set_ylim(0, 100)
    ax.set_xticks(vr["roc_year"])
    ax.set_xlim(vr["roc_year"].min() - 0.6, vr["roc_year"].max() + 2.4)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.grid(axis="x", visible=False)
    ax.legend(ncol=3, loc="upper left", bbox_to_anchor=(0, 1.12), fontsize=9.5)
    ax.set_title("圖 A6　各車種通行費收入占比", loc="left", pad=26)
    ax.set_xlabel("年度（民國）")
    note(fig, src)
    fig.tight_layout()
    save(fig, "A_fig6_vehicle_revenue_share.png")

    print(t5.to_string(index=False))
    print(f"短途占比與免費天數比例相關係數（剔除107年10月）：{r:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
