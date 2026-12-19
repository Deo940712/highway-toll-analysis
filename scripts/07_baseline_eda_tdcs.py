"""07 TDCS 路段 × 時段交通基準與探索性分析（分工規劃步驟三第 2、3 點）

輸入  data/processed/tdcs/{m03a_15min, m05a_15min, gantry.parquet, calendar_used.parquet}
      outputs/tables/tdcs_anomaly_gantry_days.csv（06 標記的異常門架日，此處剔除）
輸出  data/processed/baseline.parquet          門架 × 日別 × 星期 × 15 分鐘時段 × 車種的平均流量與車速
      outputs/figures/A_fig7_speed_heatmap_國1.png、A_fig8_speed_heatmap_國3.png
      outputs/figures/A_fig9_volume_box_daytype.png
      outputs/tables/eda_tdcs_daytype_summary.csv、eda_tdcs_gantry_daily.csv、eda_tdcs_heatmap_minspeed.csv

基準的定義
  mean_volume     該門架該時段 15 分鐘交通量（M03A）的逐日平均，單位：輛／15 分鐘
  mean_speed_kmh  以該門架為起點的主線路段（M05A）空間平均速率逐日平均；
                  每日每時段的速率 = Σ交通量 ÷ Σ(交通量 / 速率)（交通量加權調和平均）
  n_days          納入平均的日數；跨星期彙整時請以 n_days 加權
  vehicle_type    31 小客車、32 小貨車、41 大客車、42 大貨車、5 聯結車、0 全車種
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import BoundaryNorm, ListedColormap

ROOT = Path(__file__).resolve().parents[1]
TD = ROOT / "data" / "processed" / "tdcs"
FIG = ROOT / "outputs" / "figures"
TAB = ROOT / "outputs" / "tables"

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
DAY_TYPES = ["平日", "一般假日", "連續假期"]


def save(fig, name):
    fig.savefig(FIG / name, facecolor="white")
    plt.close(fig)
    print("  圖：", name)


def load():
    cal = pd.read_parquet(TD / "calendar_used.parquet")
    g = pd.read_parquet(TD / "gantry.parquet")
    an = pd.read_csv(TAB / "tdcs_anomaly_gantry_days.csv", parse_dates=["date"])
    bad = set(zip(an["gantry_id"], an["date"]))
    return cal, g, bad


def drop_bad(df, col, bad):
    key = list(zip(df[col].astype(str), df["date"]))
    return df[[k not in bad for k in key]]


def build_baseline(cal, g, bad):
    # 流量：M03A 15 分鐘
    v = pd.read_parquet(TD / "m03a_15min", columns=["ts", "gantry_id", "vehicle_type", "volume"])
    v["gantry_id"] = v["gantry_id"].astype(str)
    tot = v.groupby(["ts", "gantry_id"], as_index=False)["volume"].sum().assign(vehicle_type=0)
    v = pd.concat([v, tot], ignore_index=True)
    v["date"] = v["ts"].dt.normalize()
    v = drop_bad(v, "gantry_id", bad)

    # 車速：M05A 15 分鐘，主線路段，以起點門架對應
    s = pd.read_parquet(TD / "m05a_15min")
    s = s[s["is_mainline"]].copy()
    for c in ["gantry_from", "gantry_to"]:
        s[c] = s[c].astype(str)
    ok = s["speed_kmh"].notna() & (s["volume"] > 0)
    s["_t"] = (s["volume"] / s["speed_kmh"]).where(ok, 0)
    s["_v"] = s["volume"].where(ok, 0)
    allv = s.groupby(["ts", "gantry_from", "gantry_to"], as_index=False)[["_v", "_t"]].sum()
    allv["speed_kmh"] = (allv["_v"] / allv["_t"]).where(allv["_t"] > 0)
    s = pd.concat([s[["ts", "gantry_from", "gantry_to", "vehicle_type", "speed_kmh"]],
                   allv.assign(vehicle_type=0)[["ts", "gantry_from", "gantry_to", "vehicle_type", "speed_kmh"]]],
                  ignore_index=True)
    s["date"] = s["ts"].dt.normalize()
    s = drop_bad(s, "gantry_from", bad).rename(columns={"gantry_from": "gantry_id"})

    x = v.merge(s, on=["ts", "date", "gantry_id", "vehicle_type"], how="left")
    x = x.merge(cal[["date", "weekday", "day_type"]], on="date")
    x["time_slot"] = x["ts"].dt.strftime("%H:%M")
    keys = ["gantry_id", "day_type", "weekday", "time_slot", "vehicle_type"]
    b = x.groupby(keys).agg(mean_volume=("volume", "mean"), mean_speed_kmh=("speed_kmh", "mean"),
                            n_days=("date", "nunique"), n_speed_days=("speed_kmh", "count"),
                            segment_to=("gantry_to", "first")).reset_index()
    b = b.merge(g[["gantry_id", "road", "direction", "km"]], on="gantry_id", how="left")
    b = b[["road", "direction", "gantry_id", "km", "segment_to", "day_type", "weekday", "time_slot",
           "vehicle_type", "mean_volume", "mean_speed_kmh", "n_days", "n_speed_days"]]
    b = b.sort_values(["road", "direction", "km", "day_type", "weekday", "time_slot", "vehicle_type"])
    b["vehicle_type"] = b["vehicle_type"].astype("int16")
    b["mean_volume"] = b["mean_volume"].astype("float32")
    b["mean_speed_kmh"] = b["mean_speed_kmh"].astype("float32")
    b.to_parquet(ROOT / "data" / "processed" / "baseline.parquet", index=False)
    print("baseline rows:", len(b))
    return b, x


def pooled(b, vt):
    """跨星期以 n_days 加權，得到 門架 × 日別 × 時段 的平均（與 baseline 一致）。"""
    z = b[b["vehicle_type"] == vt].copy()
    z["wv"] = z["mean_volume"] * z["n_days"]
    z["ws"] = z["mean_speed_kmh"] * z["n_speed_days"]
    p = z.groupby(["road", "direction", "gantry_id", "km", "day_type", "time_slot"]).agg(
        wv=("wv", "sum"), ws=("ws", "sum"), n=("n_days", "sum"), ns=("n_speed_days", "sum")).reset_index()
    p["mean_volume"] = p["wv"] / p["n"]
    p["mean_speed_kmh"] = (p["ws"] / p["ns"]).where(p["ns"] > 0)
    return p.drop(columns=["wv", "ws"])


def heatmap(p, road, fname):
    # 分級色階：90 km/h 以上近白，越慢越深（單一色相）
    bounds = [0, 30, 40, 50, 60, 70, 80, 90, 200]
    cmap = ListedColormap(["#0e3d7e", "#1757ac", "#2370cd", "#338ced", "#6aabf1", "#9dc8f7",
                           "#cce3fd", "#f5f9ff"])
    cmap.set_bad("#e0e0e0")
    norm = BoundaryNorm(bounds, cmap.N)
    fig, axes = plt.subplots(2, 3, figsize=(16, 9), sharex=True)
    mins = []
    for i, dirn in enumerate(["南下", "北上"]):
        for j, dt in enumerate(DAY_TYPES):   # 平日／一般假日／連續假期，與日期表三種日別一致
            ax = axes[i, j]
            z = p[(p["road"] == road) & (p["direction"] == dirn) & (p["day_type"] == dt)]
            m = z.pivot_table(index="km", columns="time_slot", values="mean_speed_kmh")
            m = m.sort_index()  # 北端（里程小）在上
            im = ax.imshow(m.values, aspect="auto", cmap=cmap, norm=norm,
                           extent=[0, 24, m.index.max(), m.index.min()], interpolation="nearest")
            ax.grid(False)
            n = int(z["n"].max()) if len(z) else 0
            ax.set_title(f"{road} {dirn}｜{dt}（{n} 天平均）", fontsize=12)
            ax.set_xticks(range(0, 25, 3))
            if i == 1:
                ax.set_xlabel("時段（時）")
            if j == 0:
                ax.set_ylabel("里程（公里，上＝北端）")
            k = z.loc[z["mean_speed_kmh"].idxmin()] if z["mean_speed_kmh"].notna().any() else None
            if k is not None:
                mins.append(dict(road=road, direction=dirn, day_type=dt, gantry_id=k["gantry_id"],
                                 km=k["km"], time_slot=k["time_slot"],
                                 min_speed_kmh=round(float(k["mean_speed_kmh"]), 1),
                                 median_speed_kmh=round(float(z["mean_speed_kmh"].median()), 1)))
    cb = fig.colorbar(im, ax=axes, shrink=0.6, pad=0.02, ticks=bounds[1:-1])
    cb.ax.set_yticklabels([str(b) for b in bounds[1:-1]])
    cb.set_label("小客車平均車速（km/h），越深越慢", color=INK2)
    cb.outline.set_visible(False)
    fig.suptitle(f"{road}「門架 × 時段」車速：平日、一般假日與端午連假", x=0.06, ha="left", y=0.98,
                 fontsize=14, fontweight="bold")
    fig.text(0.06, 0.035, "資料：TDCS M05A，113 年 5/25–6/24；一般假日為連假以外的週六、日（8 天），連續假期為端午節 6/8–6/10。每格為該門架起算主線路段的 15 分鐘平均車速，灰色為無資料。",
             fontsize=8.5, color=INK2)
    save(fig, fname)
    return mins


def boxplot(x, cal, bad):
    d = (x[x["vehicle_type"] == 0].groupby(["gantry_id", "date"], as_index=False)["volume"].sum())
    d = d.merge(cal[["date", "weekday", "day_type", "holiday_day_n"]], on="date")
    wk = d[d["day_type"] == "平日"].groupby("gantry_id")["volume"].mean().rename("weekday_mean")
    d = d.merge(wk, on="gantry_id")
    d = d[d["weekday_mean"] > 0]
    d["index"] = d["volume"] / d["weekday_mean"]

    def cat(r):
        if r["day_type"] == "連續假期":
            return f"連假第{int(r['holiday_day_n'])}天"
        if r["day_type"] == "一般假日":
            return "一般週六" if r["weekday"] == 6 else "一般週日"
        return "平日"
    d["category"] = d.apply(cat, axis=1)
    d.to_csv(TAB / "eda_tdcs_gantry_daily.csv", index=False, encoding="utf-8-sig")

    order = ["平日", "一般週六", "一般週日", "連假第1天", "連假第2天", "連假第3天"]
    data = [d.loc[d["category"] == c, "index"].values for c in order]
    fig, ax = plt.subplots(figsize=(10, 5.2))
    bp = ax.boxplot(data, widths=0.55, patch_artist=True, showfliers=True,
                    medianprops=dict(color=INK, linewidth=1.6),
                    whiskerprops=dict(color=INK2), capprops=dict(color=INK2),
                    flierprops=dict(marker="o", markersize=3, markerfacecolor=INK2,
                                    markeredgecolor="none", alpha=0.35))
    for k, patch in enumerate(bp["boxes"]):
        patch.set_facecolor(C2 if order[k].startswith("連假") else C1)
        patch.set_alpha(0.85)
        patch.set_edgecolor("white")
    ax.set_xticks(range(1, len(order) + 1), [f"{c}\n(n={len(v):,})" for c, v in zip(order, data)])
    ax.axhline(1, color=INK2, linewidth=1, linestyle="--")
    for k, v in enumerate(data):
        med = np.median(v)
        ax.text(k + 1.3, med, f"{med:.2f}", va="center", fontsize=9.5, color=INK)
    ax.set_ylabel("門架全日交通量 ÷ 同門架平日平均\n（虛線＝1，即與平日相同）")
    ax.set_title("門架全日交通量：平日、一般週末與端午連假", loc="left")
    ax.set_xlim(0.4, len(order) + 0.6)
    fig.text(0.01, -0.02, "資料：TDCS M03A，113 年 5/25–6/24，全車種；每個點為一個門架日，已剔除 06 標記的異常門架日。"
             "連假第 1–3 天為 6/8（六）、6/9（日）、6/10（一）。", fontsize=8.5, color=INK2, ha="left", va="top")
    save(fig, "A_fig9_volume_box_daytype.png")
    summ = d.groupby("category")["index"].describe()[["count", "25%", "50%", "75%"]].reindex(order)
    return d, summ


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    cal, g, bad = load()
    b, x = build_baseline(cal, g, bad)

    p31 = pooled(b, 31)
    mins = heatmap(p31, "國1", "A_fig7_speed_heatmap_國1.png")
    mins += heatmap(p31, "國3", "A_fig8_speed_heatmap_國3.png")
    pd.DataFrame(mins).to_csv(TAB / "eda_tdcs_heatmap_minspeed.csv", index=False, encoding="utf-8-sig")

    d, box = boxplot(x, cal, bad)
    print(box)

    # 日別摘要：全網日交通量（門架通過數合計）與各路線小客車車速分布
    day = d.groupby(["date", "day_type"], as_index=False)["volume"].sum()
    s1 = day.groupby("day_type")["volume"].agg(days="count", mean_daily_gantry_passages="mean")
    p0 = pooled(b, 31)
    s2 = (p0.groupby(["day_type"])["mean_speed_kmh"]
          .agg(median_speed_kmh="median", p10_speed_kmh=lambda s: s.quantile(0.1)))
    summ = s1.join(s2).reindex(DAY_TYPES)
    summ["box_median_index"] = [box.loc["平日", "50%"],
                                np.median(d.loc[d["day_type"] == "一般假日", "index"]),
                                np.median(d.loc[d["day_type"] == "連續假期", "index"])]
    summ.round(3).to_csv(TAB / "eda_tdcs_daytype_summary.csv", encoding="utf-8-sig")
    print(summ)
    print(pd.DataFrame(mins))


if __name__ == "__main__":
    main()
