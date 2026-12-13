"""08 瓶頸路段辨識（分工規劃步驟四，B 主責）

輸入  data/processed/tdcs/{m05a_15min, gantry.parquet, calendar_used.parquet}
      outputs/tables/tdcs_anomaly_gantry_days.csv（06 標記的異常門架日，此處剔除）
輸出  outputs/tables/B_segment_profile.csv        路段 × 日別 × 小時的平均車速、壅塞重現率、PCU 流量
      outputs/tables/B_cluster_selection.csv      各群數的輪廓係數（K-means 與 Ward 階層式）
      outputs/tables/B_segment_clusters.csv       每個路段的群別與指標
      outputs/tables/B_cluster_summary.csv        各群特徵
      outputs/tables/B_bottleneck_list.csv        瓶頸路段清單（含壅塞時段）
      outputs/tables/B_shift_capacity.csv         瓶頸時段的替代時段容量
      outputs/tables/B_threshold_sensitivity.csv  壅塞門檻 40／60／80 km/h 的瓶頸數敏感度
      outputs/figures/B_fig1_silhouette.png、B_fig2_cluster_profiles.png、
      B_fig3_recurrence_map.png、B_fig4_shift_capacity.png

定義
  路段         M05A 主線路段（起點門架 → 下游門架），只取國1、國1高架、國3
  全車種車速   各車種交通量加權調和平均（與 07 相同）
  壅塞         15 分鐘全車種車速 < THRESH（預設 60 km/h，敏感度 40／80）
  壅塞重現率   某路段、某日別、某時段中，壅塞的天數 ÷ 有資料的天數
  瓶頸時段     平日或一般假日重現率 ≥ 0.5、連續假期 ≥ 2/3（3 天中至少 2 天）的小時
  PCU          小客車／小貨車 1.0、大客車／大貨車 1.5、聯結車 2.0
  容量代理值   該路段 31 天中，小時 PCU 流量的第 99 百分位數（實測最大流量）
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

sys.stdout.reconfigure(encoding="utf-8")  # Windows 主控台預設 cp950，避免「≥」等符號印不出來
ROOT = Path(__file__).resolve().parents[1]


def find_data_root():
    """A 的清洗資料所在的專案根目錄：環境變數 HIGHWAY_DATA_ROOT → 本專案 → 同層的 A 專案 highway-toll-analysis。"""
    import os
    cands = [os.environ.get("HIGHWAY_DATA_ROOT"), ROOT, ROOT.parent / "highway-toll-analysis"]
    for c in cands:
        if c and (Path(c) / "data" / "processed" / "tdcs").exists():
            return Path(c)
    sys.exit("找不到 A 的 data/processed/tdcs。請把 A 的專案 clone 到本專案旁邊（資料夾名 highway-toll-analysis），"
             "或設定環境變數 HIGHWAY_DATA_ROOT 指向 A 的專案根目錄。")


A_ROOT = find_data_root()
TD = A_ROOT / "data" / "processed" / "tdcs"
FIG = ROOT / "outputs" / "figures"
TAB = ROOT / "outputs" / "tables"
FIG.mkdir(parents=True, exist_ok=True)
TAB.mkdir(parents=True, exist_ok=True)

THRESH = 60.0
SENS = [40.0, 60.0, 80.0]
ROADS = ["國1", "國1高架", "國3"]
DAY_TYPES = ["平日", "一般假日", "連續假期"]
REC_CUT = {"平日": 0.5, "一般假日": 0.5, "連續假期": 2 / 3}
PCE = {31: 1.0, 32: 1.0, 41: 1.5, 42: 1.5, 5: 2.0}
SEED = 42

C1, C2, C3, C4 = "#257de0", "#f47230", "#00b894", "#8e44ad"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.family": ["Microsoft JhengHei", "Microsoft YaHei", "sans-serif"],
    "axes.unicode_minus": False, "font.size": 11, "axes.titlesize": 13, "axes.titleweight": "bold",
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.8, "axes.axisbelow": True, "figure.dpi": 150, "savefig.dpi": 200,
    "savefig.bbox": "tight", "text.color": INK, "legend.frameon": False,
})


def save(fig, name):
    fig.savefig(FIG / name, facecolor="white")
    plt.close(fig)
    print("  圖：", name)


def load_segments():
    """讀 M05A 15 分鐘主線資料 → 路段 × 15 分鐘的全車種車速與 PCU 流量。"""
    cal = pd.read_parquet(TD / "calendar_used.parquet")
    g = pd.read_parquet(TD / "gantry.parquet")
    an = pd.read_csv(A_ROOT / "outputs" / "tables" / "tdcs_anomaly_gantry_days.csv", parse_dates=["date"])
    bad = set(zip(an["gantry_id"].astype(str), an["date"]))

    s = pd.read_parquet(TD / "m05a_15min", columns=["ts", "gantry_from", "gantry_to", "is_mainline",
                                                    "vehicle_type", "volume", "speed_kmh"])
    s = s[s["is_mainline"]].copy()
    s["gantry_from"] = s["gantry_from"].astype(str)
    s["gantry_to"] = s["gantry_to"].astype(str)
    ok = s["speed_kmh"].notna() & (s["volume"] > 0)
    s["_t"] = (s["volume"] / s["speed_kmh"]).where(ok, 0.0)
    s["_v"] = s["volume"].where(ok, 0)
    s["_pcu"] = s["volume"] * s["vehicle_type"].map(PCE).fillna(1.0)
    a = s.groupby(["ts", "gantry_from", "gantry_to"], as_index=False, observed=True)[["_v", "_t", "_pcu", "volume"]].sum()
    a["speed"] = (a["_v"] / a["_t"]).where(a["_t"] > 0)
    a["date"] = a["ts"].dt.normalize()
    a = a[[(gf, d) not in bad for gf, d in zip(a["gantry_from"], a["date"])]]
    a = a.merge(cal[["date", "weekday", "day_type"]], on="date")
    a["hour"] = a["ts"].dt.hour
    gi = g.set_index("gantry_id")
    a["road"] = a["gantry_from"].map(gi["road"])
    a["direction"] = a["gantry_from"].map(gi["direction"])
    a["km_from"] = a["gantry_from"].map(gi["km"])
    a["km_to"] = a["gantry_to"].map(gi["km"])
    a = a[a["road"].isin(ROADS)].copy()
    a["seg"] = a["gantry_from"] + "→" + a["gantry_to"]
    a = a.rename(columns={"_pcu": "pcu"})
    print("路段數：", a["seg"].nunique(), "；15 分鐘筆數：", len(a))
    return a, cal


def seg_label(r):
    lo, hi = sorted([r.km_from, r.km_to])
    return f"{r.road} {r.direction} {lo:.1f}–{hi:.1f} km"


def profiles(a, thresh):
    """路段 × 日別 × 小時：平均車速（調和）、壅塞重現率、平均 PCU 流量。"""
    a = a.copy()
    a["cong"] = (a["speed"] < thresh).astype(float).where(a["speed"].notna())
    # 15 分鐘 → 小時：重現率取該小時 4 個時段的平均（＝該小時壅塞時間比例的逐日平均）
    hd = a.groupby(["seg", "date", "day_type", "hour"], observed=True).agg(
        cong=("cong", "mean"), _v=("_v", "sum"), _t=("_t", "sum"), pcu=("pcu", "sum")).reset_index()
    hd["speed"] = (hd["_v"] / hd["_t"]).where(hd["_t"] > 0)
    # 一天一小時中若 ≥ 2 個 15 分鐘時段壅塞，記為該小時壅塞
    hd["cong_hour"] = (hd["cong"] >= 0.5).astype(float).where(hd["cong"].notna())
    p = hd.groupby(["seg", "day_type", "hour"]).agg(
        rec=("cong_hour", "mean"), n_days=("cong_hour", "count"),
        _v=("_v", "sum"), _t=("_t", "sum"), pcu=("pcu", "mean")).reset_index()
    p["speed"] = (p["_v"] / p["_t"]).where(p["_t"] > 0)
    return p.drop(columns=["_v", "_t"]), hd


def bottlenecks(p, meta):
    p = p.copy()
    p["cut"] = p["day_type"].map(REC_CUT)
    p["is_bn"] = p["rec"] >= p["cut"] - 1e-9
    bn = p[p["is_bn"]]
    rows = []
    for (seg, dt), gdf in bn.groupby(["seg", "day_type"]):
        hrs = sorted(gdf["hour"].tolist())
        # 連續小時合併成時段
        spans, start, prev = [], hrs[0], hrs[0]
        for h in hrs[1:]:
            if h != prev + 1:
                spans.append((start, prev)); start = h
            prev = h
        spans.append((start, prev))
        rows.append({"seg": seg, "day_type": dt, "n_hours": len(hrs),
                     "peak_spans": "、".join(f"{a:02d}–{b + 1:02d}時" for a, b in spans),
                     "max_rec": gdf["rec"].max(), "min_speed": gdf["speed"].min(),
                     "mean_speed_bn": gdf["speed"].mean()})
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out = out.merge(meta, on="seg", how="left")
    return out.sort_values(["day_type", "n_hours", "max_rec"], ascending=[True, False, False])


def shift_capacity(p, bnl, cap):
    """每個瓶頸路段 × 日別：壅塞時段前後 2 小時（本身不壅塞者）的 v/c 與可承接 PCU。"""
    rows = []
    pi = p.set_index(["seg", "day_type", "hour"])
    for r in bnl.itertuples():
        hrs = set(p[(p.seg == r.seg) & (p.day_type == r.day_type) & (p.rec >= REC_CUT[r.day_type] - 1e-9)].hour)
        shoulders = sorted({h + d for h in hrs for d in (-2, -1, 1, 2) if 0 <= h + d <= 23} - hrs)
        c = cap.get(r.seg, np.nan)
        peak_pcu = sum(pi.loc[(r.seg, r.day_type, h), "pcu"] for h in hrs)
        sh = [(h, pi.loc[(r.seg, r.day_type, h), "pcu"]) for h in shoulders if (r.seg, r.day_type, h) in pi.index]
        sh_ok = [(h, v) for h, v in sh if pi.loc[(r.seg, r.day_type, h), "rec"] < 0.2]
        # 以 0.85 倍容量為「可穩定運作」上限，計算鄰近離峰小時還能再容納的 PCU
        room = sum(max(0.0, 0.85 * c - v) for _, v in sh_ok)
        vc = np.mean([v / c for _, v in sh_ok]) if sh_ok else np.nan
        rows.append({"seg": r.seg, "label": r.label, "day_type": r.day_type, "peak_spans": r.peak_spans,
                     "n_peak_hours": len(hrs), "capacity_pcu_h": c,
                     "peak_vc": np.mean([pi.loc[(r.seg, r.day_type, h), "pcu"] / c for h in hrs]),
                     "shoulder_hours": "、".join(f"{h:02d}" for h, _ in sh_ok),
                     "shoulder_vc": vc, "room_pcu": room, "peak_pcu": peak_pcu,
                     "room_share_of_peak": room / peak_pcu if peak_pcu else np.nan})
    out = pd.DataFrame(rows)
    out["shift_feasible"] = np.select(
        [out["room_share_of_peak"] >= 0.10, out["room_share_of_peak"] >= 0.03],
        ["可承接（≥10%）", "有限（3–10%）"], "不足（<3%）")
    return out


def cluster(p, meta):
    """以平日／一般假日／連假三種 24 小時『壅塞指數』曲線（72 維）為特徵分群。"""
    ff = p.groupby("seg")["speed"].quantile(0.85).rename("ff")
    q = p.merge(ff, on="seg")
    q["ci"] = (1 - q["speed"] / q["ff"]).clip(lower=0)
    X = q.pivot_table(index="seg", columns=["day_type", "hour"], values="ci")
    X = X.reindex(columns=pd.MultiIndex.from_product([DAY_TYPES, range(24)]))
    X = X.interpolate(axis=1, limit_direction="both").fillna(0)
    sel = []
    Z = linkage(X.values, method="ward")
    for k in range(2, 9):
        km = KMeans(n_clusters=k, n_init=20, random_state=SEED).fit(X.values)
        hc = fcluster(Z, k, criterion="maxclust")
        sel.append({"k": k, "silhouette_kmeans": silhouette_score(X.values, km.labels_),
                    "silhouette_ward": silhouette_score(X.values, hc), "inertia": km.inertia_})
    sel = pd.DataFrame(sel)
    # 選擇：k ≥ 3 中輪廓係數最高者（k=2 只會分出「壅塞／不壅塞」，不足以區分型態；選擇規則見第七章）
    k_best = int(sel[sel.k >= 3].sort_values("silhouette_kmeans", ascending=False).iloc[0]["k"])
    km = KMeans(n_clusters=k_best, n_init=50, random_state=SEED).fit(X.values)
    lab = pd.Series(km.labels_, index=X.index, name="cluster_raw")
    cen = pd.DataFrame(km.cluster_centers_, columns=X.columns)
    m = pd.DataFrame({dt: cen[dt].mean(axis=1) for dt in DAY_TYPES})
    seg_cl = lab.to_frame().reset_index().merge(meta, on="seg", how="left")
    return X, sel, k_best, seg_cl, cen, m


def name_clusters(seg_cl):
    """依各群「平均瓶頸小時數」命名：
    三種日別都 < 0.5 小時 → 順暢型；平日最多 → 平日尖峰型；否則連假最多 → 連假瓶頸型，一般假日最多 → 假日瓶頸型。
    同名者依瓶頸小時數加上（重）（輕）。"""
    h = seg_cl.groupby("cluster_raw")[[f"bn_hours_{dt}" for dt in DAY_TYPES]].mean()
    h.columns = DAY_TYPES
    names = {}
    for c, r in h.iterrows():
        if r.max() < 0.5:
            names[c] = "順暢型"
        elif r["平日"] >= r.max() - 1e-9:
            names[c] = "平日尖峰型"
        elif r["連續假期"] >= r.max() - 1e-9:
            names[c] = "連假瓶頸型"
        else:
            names[c] = "假日瓶頸型"
    groups = {}
    for c in h.max(axis=1).sort_values(ascending=False).index:
        groups.setdefault(names[c], []).append(c)
    for n, cs in groups.items():
        if len(cs) > 1:
            for i, c in enumerate(cs):
                names[c] = f"{n}（{'重' if i == 0 else '輕' if i == len(cs) - 1 else '中'}）"
    return names


def main():
    a, cal = load_segments()
    meta = a.groupby("seg").agg(road=("road", "first"), direction=("direction", "first"),
                                km_from=("km_from", "first"), km_to=("km_to", "first")).reset_index()
    meta["label"] = meta.apply(seg_label, axis=1)

    # 容量代理值：小時 PCU 流量第 99 百分位
    _, hd = profiles(a, THRESH)
    cap = hd.groupby("seg")["pcu"].quantile(0.99)

    # ---- 主結果（60 km/h）
    p, _ = profiles(a, THRESH)
    p = p.merge(meta[["seg", "label", "road", "direction"]], on="seg")
    p.to_csv(TAB / "B_segment_profile.csv", index=False, encoding="utf-8-sig")
    bnl = bottlenecks(p, meta)
    bnl.to_csv(TAB / "B_bottleneck_list.csv", index=False, encoding="utf-8-sig")
    print("瓶頸（路段×日別）：", len(bnl), "；不重複路段：", bnl["seg"].nunique())
    print(bnl.groupby("day_type")["seg"].nunique())

    sc = shift_capacity(p, bnl, cap)
    sc.to_csv(TAB / "B_shift_capacity.csv", index=False, encoding="utf-8-sig")
    print(sc["shift_feasible"].value_counts())

    # ---- 門檻敏感度
    sens = []
    for t in SENS:
        pt, _ = profiles(a, t)
        b = bottlenecks(pt, meta)
        for dt in DAY_TYPES:
            bb = b[b.day_type == dt] if len(b) else b
            sens.append({"threshold_kmh": t, "day_type": dt, "n_segments": bb["seg"].nunique() if len(bb) else 0,
                         "segment_hours": int(bb["n_hours"].sum()) if len(bb) else 0})
    sens = pd.DataFrame(sens)
    sens.to_csv(TAB / "B_threshold_sensitivity.csv", index=False, encoding="utf-8-sig")
    print(sens.pivot(index="threshold_kmh", columns="day_type", values="n_segments"))

    # ---- 分群
    X, sel, k_best, seg_cl, cen, m = cluster(p, meta)
    sel.to_csv(TAB / "B_cluster_selection.csv", index=False, encoding="utf-8-sig")
    print(sel.round(3).to_string(index=False)); print("選定群數：", k_best)

    # 每路段指標：各日別最大重現率、瓶頸小時數、容量
    piv = p.pivot_table(index="seg", columns="day_type", values="rec", aggfunc="max").add_prefix("max_rec_")
    nh = bnl.pivot_table(index="seg", columns="day_type", values="n_hours", aggfunc="sum").add_prefix("bn_hours_")
    seg_cl = seg_cl.merge(piv, on="seg", how="left").merge(nh, on="seg", how="left")
    seg_cl["capacity_pcu_h"] = seg_cl["seg"].map(cap)
    for dt in DAY_TYPES:
        seg_cl[f"bn_hours_{dt}"] = seg_cl.get(f"bn_hours_{dt}", pd.Series(0, index=seg_cl.index)).fillna(0).astype(int)
    names = name_clusters(seg_cl)
    seg_cl.insert(1, "cluster", seg_cl["cluster_raw"].map(names))
    cen, m = cen.rename(index=names), m.rename(index=names)
    seg_cl = seg_cl.sort_values(["road", "direction", "km_from"])
    seg_cl.to_csv(TAB / "B_segment_clusters.csv", index=False, encoding="utf-8-sig")

    summ = seg_cl.groupby("cluster").agg(
        n_segments=("seg", "count"),
        國1=("road", lambda s: (s == "國1").sum()), 國1高架=("road", lambda s: (s == "國1高架").sum()),
        國3=("road", lambda s: (s == "國3").sum()),
        mean_max_rec_平日=("max_rec_平日", "mean"), mean_max_rec_一般假日=("max_rec_一般假日", "mean"),
        mean_max_rec_連續假期=("max_rec_連續假期", "mean"),
        mean_bn_hours_平日=("bn_hours_平日", "mean"), mean_bn_hours_一般假日=("bn_hours_一般假日", "mean"),
        mean_bn_hours_連續假期=("bn_hours_連續假期", "mean")).reset_index()
    summ = summ.merge(m.add_prefix("mean_ci_").reset_index(names="cluster"), on="cluster")
    summ.to_csv(TAB / "B_cluster_summary.csv", index=False, encoding="utf-8-sig")
    print(summ.round(2).to_string(index=False))

    # ---- 圖 B1：輪廓係數
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    ax.plot(sel.k, sel.silhouette_kmeans, "o-", color=C1, label="K-means")
    ax.plot(sel.k, sel.silhouette_ward, "s--", color=C2, label="Ward 階層式")
    ax.axvline(k_best, color=INK2, lw=1, ls=":")
    ax.text(k_best + 0.1, ax.get_ylim()[1] * 0.98, f"選定 k = {k_best}", va="top", fontsize=9.5, color=INK2)
    ax.set_xlabel("群數 k"); ax.set_ylabel("平均輪廓係數"); ax.legend()
    ax.set_title("圖 B1　群數選擇：輪廓係數")
    save(fig, "B_fig1_silhouette.png")

    # ---- 圖 B2：各群三種日別的 24 小時壅塞指數曲線
    cols = [C1, C2, C3, C4, "#e84393", "#636e72", "#fdcb6e", "#0984e3"]
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.8), sharey=True)
    for ax, dt in zip(axes, DAY_TYPES):
        for i, (name, r) in enumerate(cen.iterrows()):
            n = int((seg_cl.cluster == name).sum())
            ax.plot(range(24), r[dt].values, color=cols[i % len(cols)], lw=2, label=f"{name}（{n} 段）")
        ax.set_title(dt, fontsize=12); ax.set_xticks(range(0, 24, 3)); ax.set_xlabel("時")
    axes[0].set_ylabel("壅塞指數＝1－車速／自由車速")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=len(l), bbox_to_anchor=(0.5, -0.1), fontsize=10)
    fig.suptitle("圖 B2　各群路段的 24 小時壅塞指數（群中心）", fontsize=13, fontweight="bold", y=1.03)
    save(fig, "B_fig2_cluster_profiles.png")

    # ---- 圖 B3：瓶頸位置（各路線方向 × 里程，最大重現率）
    fig, axes = plt.subplots(2, 2, figsize=(13, 6.5), sharex="col")
    combos = [("國1", "南下"), ("國1", "北上"), ("國3", "南下"), ("國3", "北上")]
    for ax, (rd, dr) in zip(axes.ravel(), combos):
        d = seg_cl[(seg_cl.road.isin([rd, rd + "高架"])) & (seg_cl.direction == dr)].copy()
        d["km"] = d[["km_from", "km_to"]].mean(axis=1)
        for dt, c, mk in zip(DAY_TYPES, [C1, C2, C4], ["o", "s", "^"]):
            ax.scatter(d["km"], d[f"max_rec_{dt}"], s=14, color=c, marker=mk, label=dt, alpha=0.8)
        ax.axhline(0.5, color=INK2, ls=":", lw=1)
        ax.set_title(f"{rd} {dr}", fontsize=12); ax.set_ylim(-0.03, 1.05)
        ax.set_ylabel("單小時最大壅塞重現率")
    axes[1, 0].set_xlabel("里程（km）"); axes[1, 1].set_xlabel("里程（km）")
    axes[0, 1].legend(loc="upper right", fontsize=9)
    fig.suptitle(f"圖 B3　各路段壅塞重現率（車速 < {THRESH:.0f} km/h）；虛線為瓶頸門檻 0.5",
                 fontsize=13, fontweight="bold", y=1.01)
    save(fig, "B_fig3_recurrence_map.png")

    # ---- 圖 B4：替代時段容量（前 15 個瓶頸，依瓶頸小時數）
    top = sc.sort_values(["n_peak_hours", "peak_vc"], ascending=False).head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, 6))
    y = np.arange(len(top))
    ax.barh(y - 0.2, top["peak_vc"], height=0.38, color=C2, label="壅塞時段 v/c")
    ax.barh(y + 0.2, top["shoulder_vc"], height=0.38, color=C1, label="前後 2 小時（未壅塞）v/c")
    ax.axvline(0.85, color=INK2, ls=":", lw=1); ax.text(0.86, len(top) - 0.6, "0.85", fontsize=9, color=INK2)
    ax.set_yticks(y); ax.set_yticklabels([f"{l}｜{d}｜{s}" for l, d, s in zip(top.label, top.day_type, top.peak_spans)], fontsize=8.5)
    ax.set_xlabel("流量／容量代理值（PCU）")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=2, fontsize=9.5)
    ax.set_title("圖 B4　瓶頸時段與鄰近時段的容量利用率")
    save(fig, "B_fig4_shift_capacity.png")


if __name__ == "__main__":
    main()
