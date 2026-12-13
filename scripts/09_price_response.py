"""09 價格反應估計（分工規劃步驟五，B 主責）

TDCS 公開歷史檔最早只到 2021-06-22，103 年國 5 試辦期間沒有門架資料，因此依分工規劃第十節的風險因應，
改以本專案已有的 113 年端午連假（2024-06-08～06-10）作為案例。當時高公局的收費措施有三項：
  (1) 國道全線採「單一費率」（無每日 20 公里免費）
  (2) 國 3「新竹系統－燕巢系統」在單一費率之外再打 8 折  → 設計一：路線價差 DID／DDD
  (3) 每日 0～5 時全線暫停收費，5 時起恢復收費          → 設計二：5 時收費恢復的時間斷點
（措施內容與出處見第八章 8.1；費率數值請 D 以高公局當年新聞稿原文核對。）

設計一：國 3 八折路段 vs 國 1 平行路段
  處理組 國 3 里程 106–380 km 的主線門架（新竹系統約 103 km、燕巢系統約 383 km，邊界各留緩衝）
  對照組 國 1 里程 95–372 km 的主線門架（同一走廊的平行路線）
  (a) DID     ln Y_gd = β·(國3八折_g × 連假_d) + 門架×休息日 FE + 日期 FE；Y = 收費時段 5–24 時通過量
              「休息日」= 週六、週日與國定假日（6/10 為週一但放假，與週末同一類）
  (b) DDD     同一門架加入 0–5 時（兩條路都免費、沒有價差）：β 只取「收費時段才有」的國 3 增量，
              扣掉連假旅客本來就偏好國 3（長途、南下）的部分
  (c) 走廊 DDD＋壅塞控制
              國 3／國 1 交通量比（日 × 小時）對「連假×收費時段」迴歸，再控制國 1 走廊當時的壅塞指數，
              扣掉「國 1 塞車才改走國 3」的部分。這是最保守的估計。
  彈性   ε = β ÷ ln(0.8)；國 3 在連假收費時段相對國 1 便宜 20%，平常日兩者費率相同。
         這是「路線選擇彈性」（國 3 交通量對國 3 相對價格），不是總需求彈性。
  國 3 八折自 103 年起幾乎每個連假都實施，找不到「有連假、沒八折」的對照連假，所以 (a) 只能當上限，
  (b)(c) 逐步扣除非價格因素，三者構成彈性區間。

設計二：5 時恢復收費的時間斷點（RD in time）
  每天以 04:00–05:55 的 5 分鐘全國主線門架通過量，在 05:00 兩側各擬合線性趨勢，估計 05:00 的跳躍（log 點）
  連假 3 天的平均跳躍 − 一般日 28 天的平均跳躍 = J
  弧彈性 ε_arc = (e^J − 1)/(e^J + 1)（價格由 0 變正值，價格中點變化率為 200%）
  這是極短期的「時段移轉彈性」，只反映 5 點附近幾分鐘的提前，不等於尖峰調價的效果。

輸出  outputs/tables/B_did_main.csv、B_did_by_vehicle.csv、B_did_by_period.csv、B_did_placebo.csv、
      B_event_study.csv、B_corridor_hourly.csv、B_rd_daily_jumps.csv、B_rd_summary.csv、
      B_elasticity_results.csv（交給 C）
      outputs/figures/B_fig5_event_study.png、B_fig6_placebo.png、B_fig7_rd_0500.png、B_fig8_elasticity.png
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import norm

sys.stdout.reconfigure(encoding="utf-8")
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

HOLIDAY = pd.to_datetime(["2024-06-08", "2024-06-09", "2024-06-10"])
TREAT_KM = (106.0, 380.0)     # 國 3 八折路段（內縮）
BUFFER_KM = (100.0, 386.0)    # 國 3 邊界緩衝區：不列入處理組，也不列入「國3未打折」對照
CTRL_KM = (95.0, 372.0)       # 國 1 平行路段
PRICE_RATIO = 0.8             # 國 3 八折：相對價格
TOLL_HOURS = list(range(5, 24))
FREE_HOURS = list(range(0, 5))
VT_NAME = {0: "全車種", 31: "小客車", 32: "小貨車", 41: "大客車", 42: "大貨車", 5: "聯結車"}
PERIODS = [("早晨 05–10 時", list(range(5, 10))), ("日間 10–19 時", list(range(10, 19))),
           ("晚間 19–24 時", list(range(19, 24)))]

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


# ----------------------------------------------------------------------------- 固定效果迴歸
def fe_ols(df, y, xs, fes, cluster):
    """以交替投影吸收多組固定效果後做 OLS，標準誤為群集穩健（CR1）。回傳 {變數: (係數, 標準誤)}。"""
    Y = df[y].to_numpy(float).copy()
    X = df[xs].to_numpy(float).copy()
    codes = [pd.factorize(df[f])[0] for f in fes]
    cnts = [np.bincount(c) for c in codes]

    def demean(M):
        M = M.copy()
        for _ in range(2000):
            prev = M.copy()
            for c, n in zip(codes, cnts):
                if M.ndim == 1:
                    M -= (np.bincount(c, M) / n)[c]
                else:
                    for j in range(M.shape[1]):
                        M[:, j] -= (np.bincount(c, M[:, j]) / n)[c]
            if np.max(np.abs(M - prev)) < 1e-11:
                break
        return M

    Yd, Xd = demean(Y), demean(X)
    XtX_inv = np.linalg.inv(Xd.T @ Xd)
    b = XtX_inv @ Xd.T @ Yd
    u = Yd - Xd @ b
    cl = pd.factorize(df[cluster])[0]
    G = cl.max() + 1
    S = np.zeros((G, X.shape[1]))
    for j in range(X.shape[1]):
        S[:, j] = np.bincount(cl, Xd[:, j] * u, minlength=G)
    meat = S.T @ S
    n, k = len(Y), X.shape[1] + sum(len(nn) for nn in cnts) - (len(cnts) - 1)
    adj = G / (G - 1) * (n - 1) / max(n - k, 1)
    V = adj * XtX_inv @ meat @ XtX_inv
    return {x: (b[i], np.sqrt(V[i, i])) for i, x in enumerate(xs)}


def elasticity(beta, se, z=1.96):
    lp = np.log(PRICE_RATIO)
    a, c = (beta - z * se) / lp, (beta + z * se) / lp
    return beta / lp, min(a, c), max(a, c)


def row(spec, beta, se, **kw):
    e, lo, hi = elasticity(beta, se)
    return {"spec": spec, "beta": beta, "se": se, "p_value": 2 * (1 - norm.cdf(abs(beta / se))),
            "elasticity": e, "el_lo": lo, "el_hi": hi, **kw}


# ----------------------------------------------------------------------------- 資料
def gantry_groups():
    g = pd.read_parquet(TD / "gantry.parquet")
    g = g[~g["is_ramp"]].copy()
    t = (g.road == "國3") & g.km.between(*TREAT_KM)
    c = (g.road == "國1") & g.km.between(*CTRL_KM)
    u = (g.road == "國3") & ~g.km.between(*BUFFER_KM)
    g["group"] = np.select([t, c], ["國3八折", "國1對照"], "")
    g["group_alt"] = np.select([t, u], ["國3八折", "國3未打折"], "")
    return g


def load_hourly(g):
    cal = pd.read_parquet(TD / "calendar_used.parquet")
    v = pd.read_parquet(TD / "m03a_1h", columns=["ts", "gantry_id", "vehicle_type", "volume"])
    v["gantry_id"] = v["gantry_id"].astype(str)
    v = v[v.gantry_id.isin(g.gantry_id)]
    an = pd.read_csv(A_ROOT / "outputs" / "tables" / "tdcs_anomaly_gantry_days.csv", parse_dates=["date"])
    bad = set(zip(an["gantry_id"].astype(str), an["date"]))
    v["date"] = v["ts"].dt.normalize()
    v = v[[(a, b) not in bad for a, b in zip(v.gantry_id, v.date)]]
    v["hour"] = v["ts"].dt.hour
    rest = set(cal.loc[cal.is_holiday, "date"])
    return v, rest


def panel(v, g, rest, group_col="group", vt=0, hours=TOLL_HOURS):
    """門架 × 日 的 ln(指定時段通過量)。"""
    x = v[v.hour.isin(hours)]
    if vt:
        x = x[x.vehicle_type == vt]
    y = x.groupby(["gantry_id", "date"], as_index=False)["volume"].sum()
    y = y.merge(g[["gantry_id", "road", "direction", "km", group_col]], on="gantry_id")
    y = y[(y[group_col] != "") & (y.volume > 0)].copy()
    y["lny"] = np.log(y["volume"])
    y["treat"] = (y[group_col] == "國3八折").astype(int)
    y["hol"] = y["date"].isin(HOLIDAY).astype(int)
    y["rest"] = y["date"].isin(rest).astype(int)
    y["d"] = y["date"].dt.strftime("%m%d")
    y["gr"] = y["gantry_id"] + "_" + y["rest"].astype(str)
    return y


def did(y, post_dates=HOLIDAY):
    y = y.assign(tp=y["treat"] * y["date"].isin(post_dates).astype(int))
    r = fe_ols(y, "lny", ["tp"], ["gr", "d"], "gantry_id")
    return r["tp"]


def ddd(v, g, rest, vt=0, hours=TOLL_HOURS):
    yt = panel(v, g, rest, vt=vt, hours=hours).assign(period="toll")
    yf = panel(v, g, rest, vt=vt, hours=FREE_HOURS).assign(period="free")
    yd = pd.concat([yt, yf], ignore_index=True)
    yd["toll"] = (yd.period == "toll").astype(int)
    yd["th"] = yd.treat * yd.hol
    yd["thl"] = yd.treat * yd.hol * yd.toll
    yd["grp"] = yd.gr + "_" + yd.period
    yd["dp"] = yd.d + "_" + yd.period
    r = fe_ols(yd, "lny", ["thl", "th"], ["grp", "dp"], "gantry_id")
    return r["thl"], r["th"], len(yd)


# ----------------------------------------------------------------------------- 設計一
def corridor(v, g, rest):
    """走廊層級：日 × 小時的 ln(國3八折／國1對照) 與國 1 走廊壅塞指數。"""
    gi = g.set_index("gantry_id")["group"]
    x = v.assign(group=v.gantry_id.map(gi))
    x = x[x.group.isin(["國3八折", "國1對照"])]
    # 每個門架的通過量相加後除以門架數，兩組門架數相同，比值即平均每門架交通量比
    a = x.groupby(["date", "hour", "group"]).volume.sum().unstack()
    c = pd.DataFrame({"ln_ratio": np.log(a["國3八折"] / a["國1對照"])}).reset_index()
    # 國 1 對照走廊的壅塞指數
    s = pd.read_parquet(TD / "m05a_1h", columns=["ts", "gantry_from", "is_mainline", "volume", "speed_kmh"])
    s = s[s.is_mainline].copy()
    s["gantry_from"] = s["gantry_from"].astype(str)
    s = s[s.gantry_from.map(gi) == "國1對照"]
    ok = s.speed_kmh.notna() & (s.volume > 0)
    s = s[ok]
    s["seg_t"] = s.volume / s.speed_kmh
    seg = s.groupby(["ts", "gantry_from"]).agg(v=("volume", "sum"), t=("seg_t", "sum")).reset_index()
    seg["spd"] = seg.v / seg.t
    ff = seg.groupby("gantry_from").spd.quantile(0.85)
    seg["ci"] = (1 - seg.spd / seg.gantry_from.map(ff)).clip(lower=0)
    ci = seg.groupby("ts").apply(lambda d: np.average(d.ci, weights=d.v), include_groups=False).rename("ci_guo1")
    ci = ci.reset_index()
    ci["date"], ci["hour"] = ci.ts.dt.normalize(), ci.ts.dt.hour
    c = c.merge(ci[["date", "hour", "ci_guo1"]], on=["date", "hour"], how="left")
    c["hol"] = c.date.isin(HOLIDAY).astype(int)
    c["toll"] = c.hour.isin(TOLL_HOURS).astype(int)
    c["rest"] = c.date.isin(rest).astype(int)
    c["hl"] = c.hol * c.toll
    c["hr"] = c.hour.astype(str) + "_" + c.rest.astype(str)
    c["d"] = c.date.dt.strftime("%m%d")
    c.to_csv(TAB / "B_corridor_hourly.csv", index=False, encoding="utf-8-sig")
    return c


def design_route(v, g, rest):
    rows = []
    y = panel(v, g, rest)
    b, se = did(y)
    rows.append(row("(a) DID：國3八折 vs 國1，收費時段 5–24 時（上限）", b, se,
                    n_obs=len(y), n_gantries=y.gantry_id.nunique()))
    for lab, days in [("連假第1天 6/8（六）", HOLIDAY[:1]), ("連假第2天 6/9（日）", HOLIDAY[1:2]),
                      ("連假第3天 6/10（一）", HOLIDAY[2:])]:
        yy = y[~y.date.isin(HOLIDAY.difference(days))]
        bb, ss = did(yy, post_dates=days)
        rows.append(row(f"(a) DID 分日：{lab}", bb, ss, n_obs=len(yy), n_gantries=yy.gantry_id.nunique()))
    ya = panel(v, g, rest, group_col="group_alt")
    bb, ss = did(ya)
    rows.append(row("(a) DID 穩健性：對照組改為國3未打折路段", bb, ss, n_obs=len(ya),
                    n_gantries=ya.gantry_id.nunique()))
    (b2, s2), (bn, sn), n2 = ddd(v, g, rest)
    rows.append(row("(b) DDD：扣除 0–5 時（兩路都免費）的國3連假效果", b2, s2, n_obs=n2,
                    n_gantries=y.gantry_id.nunique(),
                    note=f"0–5 時 國3×連假 = {bn:.4f}（SE {sn:.4f}）：連假旅客本來就多走國3的部分"))
    c = corridor(v, g, rest)
    r0 = fe_ols(c, "ln_ratio", ["hl", "hol"], ["hr"], "d")
    rows.append(row("(c0) 走廊 DDD（日×小時，日期群集）", *r0["hl"], n_obs=len(c), n_gantries=np.nan))
    r1 = fe_ols(c.dropna(subset=["ci_guo1"]), "ln_ratio", ["hl", "hol", "ci_guo1"], ["hr"], "d")
    rows.append(row("(c) 走廊 DDD＋控制國1壅塞指數（下限，最保守）", *r1["hl"], n_obs=len(c), n_gantries=np.nan,
                    note=f"國1壅塞指數係數 = {r1['ci_guo1'][0]:.3f}（SE {r1['ci_guo1'][1]:.3f}）：國1每塞 0.1，國3相對交通量 +{100 * (np.exp(0.1 * r1['ci_guo1'][0]) - 1):.1f}%"))
    main = pd.DataFrame(rows)
    main.to_csv(TAB / "B_did_main.csv", index=False, encoding="utf-8-sig")
    print(main[["spec", "beta", "se", "p_value", "elasticity", "el_lo", "el_hi"]].round(4).to_string(index=False))
    for n in main.get("note", pd.Series(dtype=str)).dropna():
        print("  ", n)

    # 分車種：DID 與 DDD
    rv = []
    for vt in [0, 31, 32, 41, 42, 5]:
        bb, ss = did(panel(v, g, rest, vt=vt))
        (b3, s3), _, _ = ddd(v, g, rest, vt=vt)
        e = elasticity(bb, ss); e3 = elasticity(b3, s3)
        rv.append({"vehicle_type": vt, "vehicle": VT_NAME[vt], "beta_did": bb, "se_did": ss,
                   "el_did": e[0], "el_did_lo": e[1], "el_did_hi": e[2],
                   "beta_ddd": b3, "se_ddd": s3, "el_ddd": e3[0], "el_ddd_lo": e3[1], "el_ddd_hi": e3[2]})
    rv = pd.DataFrame(rv)
    rv.to_csv(TAB / "B_did_by_vehicle.csv", index=False, encoding="utf-8-sig")
    print(rv.round(3).to_string(index=False))

    # 分時段：DID 與 DDD
    rp = []
    for lab, hrs in PERIODS:
        bb, ss = did(panel(v, g, rest, hours=hrs))
        (b3, s3), _, _ = ddd(v, g, rest, hours=hrs)
        e = elasticity(bb, ss); e3 = elasticity(b3, s3)
        rp.append({"period": lab, "beta_did": bb, "se_did": ss, "el_did": e[0], "el_did_lo": e[1], "el_did_hi": e[2],
                   "beta_ddd": b3, "se_ddd": s3, "el_ddd": e3[0], "el_ddd_lo": e3[1], "el_ddd_hi": e3[2]})
    rp = pd.DataFrame(rp)
    rp.to_csv(TAB / "B_did_by_period.csv", index=False, encoding="utf-8-sig")
    print(rp.round(3).to_string(index=False))

    # 安慰劑：非連假期間任意連續 3 天
    yn = y[y.hol == 0]
    days = sorted(yn.date.unique())
    pl = []
    for i in range(len(days) - 2):
        win = pd.DatetimeIndex(days[i:i + 3])
        if (win[-1] - win[0]).days != 2:
            continue
        bb, ss = did(yn, post_dates=win)
        pl.append({"start": win[0].date(), "end": win[-1].date(), "beta": bb, "se": ss})
    pl = pd.DataFrame(pl)
    pl["abs_ge_main"] = pl.beta.abs() >= abs(b)
    pl.to_csv(TAB / "B_did_placebo.csv", index=False, encoding="utf-8-sig")
    p_perm = (pl.abs_ge_main.sum() + 1) / (len(pl) + 1)
    print(f"安慰劑：{len(pl)} 個視窗，β 範圍 {pl.beta.min():.4f}～{pl.beta.max():.4f}，"
          f"|β| ≥ 主估計者 {pl.abs_ge_main.sum()} 個，置換 p = {p_perm:.3f}")

    # 事件研究：每日係數。門架×休息日 FE 下，休息日與非休息日各需一個基準日（各取第一天），之後扣除非連假日平均
    ds = sorted(y.d.unique())
    restd = set(y.loc[y.rest == 1, "d"])
    refs = {min(restd), min(set(ds) - restd)}
    y2 = y.copy()
    xs = []
    for d in ds:
        if d in refs:
            continue
        y2[f"e{d}"] = ((y2.d == d) & (y2.treat == 1)).astype(int)
        xs.append(f"e{d}")
    r = fe_ols(y2, "lny", xs, ["gr", "d"], "gantry_id")
    es = pd.DataFrame([{"d": d, "coef": 0.0 if d in refs else r[f"e{d}"][0],
                        "se": 0.0 if d in refs else r[f"e{d}"][1]} for d in ds])
    es["date"] = pd.to_datetime("2024" + es.d, format="%Y%m%d")
    es["hol"] = es.date.isin(HOLIDAY)
    es["rest"] = es.date.isin(rest)
    # 休息日相對「一般休息日」平均、非休息日相對「一般平日」平均
    for rv_ in (True, False):
        k = es.rest == rv_
        es.loc[k, "coef"] = es.loc[k, "coef"] - es.loc[k & ~es.hol, "coef"].mean()
    es.to_csv(TAB / "B_event_study.csv", index=False, encoding="utf-8-sig")
    print(f"事件研究：非連假日係數標準差 {es.loc[~es.hol, 'coef'].std():.4f}"
          f"（一般休息日平均 {es.loc[es.rest & ~es.hol, 'coef'].mean():.4f}）；"
          f"連假 3 天 {es.loc[es.hol, 'coef'].round(4).tolist()}")

    fig, ax = plt.subplots(figsize=(11, 4))
    for d in es[es.rest].date:
        ax.axvspan(d - pd.Timedelta(hours=12), d + pd.Timedelta(hours=12), color="#f3f3f3", zorder=0)
    ax.axhline(0, color=INK2, lw=1)
    ax.errorbar(es.date, es.coef, yerr=1.96 * es.se, fmt="none", ecolor="#c9c9c9", elinewidth=2, zorder=1)
    ax.scatter(es.date, es.coef, c=np.where(es.hol, C2, C1), s=36, zorder=2)
    ax.set_ylabel("國3八折路段相對國1（log 點）")
    ax.set_xticks(es.date[::3]); ax.set_xticklabels([f"{d:%m/%d}" for d in es.date[::3]])
    ax.set_title("圖 B5　事件研究：國3八折路段相對國1的每日差異（收費時段 5–24 時）")
    ax.annotate("端午連假\n（國3八折）", xy=(HOLIDAY[1], es.loc[es.hol, "coef"].max()),
                xytext=(HOLIDAY[1] + pd.Timedelta(days=3), es.loc[es.hol, "coef"].max()),
                color=C2, fontsize=10, va="center", arrowprops=dict(arrowstyle="->", color=C2))
    fig.text(0.01, -0.04, "灰底為休息日（週末、國定假日）；橘點為連假 3 天。誤差線為 95% 信賴區間（門架群集標準誤）。"
             "係數已扣除非連假日的平均。", fontsize=8.5, color=INK2)
    save(fig, "B_fig5_event_study.png")

    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    ax.hist(pl.beta, bins=12, color=C1, alpha=0.85, label=f"安慰劑：任意連續 3 個非連假日（{len(pl)} 組）")
    ax.axvline(b, color=C2, lw=2.5, label=f"端午連假 DID β = {b:.3f}")
    ax.axvline(b2, color=C4, lw=2, ls="--", label=f"端午連假 DDD β = {b2:.3f}")
    ax.set_xlabel("係數 β（log 點）"); ax.set_ylabel("組數"); ax.legend(fontsize=9, loc="upper left")
    ax.set_title(f"圖 B6　安慰劑檢定（DID 置換 p = {p_perm:.3f}）")
    save(fig, "B_fig6_placebo.png")
    return main, rv, rp, pl, es, p_perm


# ----------------------------------------------------------------------------- 設計二
def design_rd(g):
    gl = set(g.gantry_id)
    v = pd.read_parquet(TD / "m03a_5min", columns=["ts", "gantry_id", "vehicle_type", "volume"])
    v["gantry_id"] = v["gantry_id"].astype(str)
    v = v[v.gantry_id.isin(gl)]
    v = v[(v.ts.dt.hour >= 3) & (v.ts.dt.hour < 7)]
    v["date"] = v.ts.dt.normalize()
    v["min"] = (v.ts - v.date).dt.total_seconds() / 60 - 300  # 距 05:00 的分鐘
    out, prof = [], None
    for vt in [0, 31, 32, 42, 5]:
        x = v if vt == 0 else v[v.vehicle_type == vt]
        a = x.groupby(["date", "min"], as_index=False)["volume"].sum()
        if vt == 0:
            prof = a.copy()
        w = a[(a["min"] >= -60) & (a["min"] < 60)].copy()
        w["lny"] = np.log(w.volume)
        w["after"] = (w["min"] >= 0).astype(float)
        for d, gd in w.groupby("date"):
            X = np.column_stack([np.ones(len(gd)), gd.after, gd["min"], gd.after * gd["min"]])
            coef, res, *_ = np.linalg.lstsq(X, gd.lny.to_numpy(), rcond=None)
            out.append({"vehicle_type": vt, "vehicle": VT_NAME[vt], "date": d.date(), "hol": d in HOLIDAY,
                        "weekend": d.day_of_week >= 5, "jump": coef[1]})
    jd = pd.DataFrame(out)
    jd.to_csv(TAB / "B_rd_daily_jumps.csv", index=False, encoding="utf-8-sig")
    arc = lambda j: (np.exp(j) - 1) / (np.exp(j) + 1)
    rows = []
    for vt, gj in jd.groupby("vehicle_type", sort=False):
        h, n = gj[gj.hol].jump, gj[~gj.hol].jump
        J = h.mean() - n.mean()
        se = np.sqrt(h.var(ddof=1) / len(h) + n.var(ddof=1) / len(n))
        rows.append({"vehicle_type": vt, "vehicle": VT_NAME[vt], "jump_holiday": h.mean(), "jump_normal": n.mean(),
                     "normal_min": n.min(), "normal_max": n.max(), "holiday_min": h.min(), "holiday_max": h.max(),
                     "J": J, "J_se": se, "J_lo": J - 1.96 * se, "J_hi": J + 1.96 * se,
                     "arc_elasticity": arc(J), "arc_lo": arc(J - 1.96 * se), "arc_hi": arc(J + 1.96 * se)})
    rs = pd.DataFrame(rows)
    rs.to_csv(TAB / "B_rd_summary.csv", index=False, encoding="utf-8-sig")
    print(rs.round(4).to_string(index=False))

    a = prof
    base = a[(a["min"] >= -60) & (a["min"] < 0)].groupby("date").volume.mean()
    a = a.assign(idx=a.volume / a.date.map(base), hol=a.date.isin(HOLIDAY))
    fig, ax = plt.subplots(figsize=(9, 4))
    for d, gd in a[~a.hol].groupby("date"):
        ax.plot(gd["min"], gd.idx, color=GRID, lw=1)
    nm = a[~a.hol].groupby("min").idx.mean()
    ax.plot(nm.index, nm.values, color=C1, lw=2.5, label="一般日平均（28 天，細灰線為各日）")
    for i, (d, gd) in enumerate(a[a.hol].groupby("date")):
        ax.plot(gd["min"], gd.idx, color=[C2, C4, C3][i], lw=2, label=f"連假 {d:%m/%d}")
    ax.axvline(0, color=INK, ls="--", lw=1)
    ax.text(2, ax.get_ylim()[1] * 0.97, "05:00 恢復收費", fontsize=9.5, va="top")
    ax.set_xticks(range(-120, 121, 30))
    ax.set_xticklabels([f"{(300 + m) // 60:02d}:{(300 + m) % 60:02d}" for m in range(-120, 121, 30)])
    ax.set_ylabel("5 分鐘通過量（04:00–04:55 平均＝1）"); ax.legend(fontsize=9, loc="upper left")
    ax.set_title("圖 B7　05:00 恢復收費前後的全國主線門架通過量")
    save(fig, "B_fig7_rd_0500.png")
    return jd, rs


# ----------------------------------------------------------------------------- 交給 C 的彈性表
def handoff(main, rv, rp, rs):
    seg = "國3 新竹系統–燕巢系統（相對國1）"
    a = main.iloc[0]
    b = main[main.spec.str.startswith("(b)")].iloc[0]
    c = main[main.spec.str.startswith("(c) ")].iloc[0]
    # 外部參照：交通部公布 103 年國 5 試辦「加價 0.5 倍、尖峰交通量減少 3.2%」（期中報告參考資料[2][3]）
    g5 = np.log(1 - 0.032) / np.log(1.5)
    rows = [
        # 綜合判斷（見第八章 8.6）：DID 為反應上限；DDD 與走廊模型扣除非價格因素後，顯示價格本身的效果
        # 小到無法與 0 區分；國 5 試辦公布值與 05:00 斷點的小客車估計都落在 −0.05～−0.1。
        {"路段": "國1、國3 瓶頸路段（推論）", "時段": "收費時段", "車種": "全車種", "彈性類型": "建議模擬值（綜合判斷）",
         "下限": round(a.elasticity, 2), "估計值": -0.10, "上限": 0.0,
         "依據": "第八章 8.6：DID 上限、DDD≈0、國5 試辦與 05:00 斷點約 −0.05～−0.1",
         "建議用途": "C 的主情境用估計值；敏感度分析用下限與上限"},
        {"路段": seg, "時段": "收費時段 05–24 時", "車種": "全車種", "彈性類型": "路線選擇｜DID（反應上限）",
         "下限": a.el_lo, "估計值": a.elasticity, "上限": a.el_hi, "依據": "B_did_main.csv (a)",
         "建議用途": "敏感度分析：反應最大"},
        {"路段": seg, "時段": "收費時段 05–24 時", "車種": "全車種", "彈性類型": "路線選擇｜DDD（扣除夜間）",
         "下限": b.el_lo, "估計值": b.elasticity, "上限": b.el_hi, "依據": "B_did_main.csv (b)",
         "建議用途": "正值表示扣除非價格因素後看不出價格效果"},
        {"路段": seg, "時段": "收費時段 05–24 時", "車種": "全車種", "彈性類型": "路線選擇｜走廊DDD＋壅塞控制",
         "下限": c.el_lo, "估計值": c.elasticity, "上限": c.el_hi, "依據": "B_did_main.csv (c)",
         "建議用途": "同上，最保守"},
        {"路段": "國5（103 年試辦）", "時段": "週六 6–12 時南下", "車種": "全車種", "彈性類型": "外部參照｜交通部公布值換算",
         "下限": np.nan, "估計值": g5, "上限": np.nan, "依據": "期中報告[2][3]：加價 0.5 倍、尖峰交通量 −3.2%",
         "建議用途": "與本研究估計對照；非因果估計、無信賴區間"},
    ]
    for r in rv.itertuples():
        if r.vehicle_type == 0:
            continue
        rows.append({"路段": seg, "時段": "收費時段 05–24 時", "車種": r.vehicle, "彈性類型": "路線選擇｜DDD",
                     "下限": r.el_ddd_lo, "估計值": r.el_ddd, "上限": r.el_ddd_hi, "依據": "B_did_by_vehicle.csv",
                     "建議用途": "分車種負擔與移轉（大客車受班表影響，不宜解讀為價格反應）"})
    for r in rp.itertuples():
        rows.append({"路段": seg, "時段": r.period, "車種": "全車種", "彈性類型": "路線選擇｜DDD",
                     "下限": r.el_ddd_lo, "估計值": r.el_ddd, "上限": r.el_ddd_hi, "依據": "B_did_by_period.csv",
                     "建議用途": "分時段差異"})
    for r in rs.itertuples():
        rows.append({"路段": "全國道主線", "時段": "05:00 收費恢復前後", "車種": r.vehicle,
                     "彈性類型": "時段移轉｜弧彈性（極短期）", "下限": min(r.arc_lo, r.arc_hi), "估計值": r.arc_elasticity,
                     "上限": max(r.arc_lo, r.arc_hi), "依據": "B_rd_summary.csv",
                     "建議用途": "方案 B 移峰量的參考下限"})
    h = pd.DataFrame(rows)
    for col in ["下限", "估計值", "上限"]:
        h[col] = h[col].round(3)
    h.to_csv(TAB / "B_elasticity_results.csv", index=False, encoding="utf-8-sig")
    print(h[["時段", "車種", "彈性類型", "下限", "估計值", "上限"]].to_string(index=False))

    # 圖 B8（大客車受班表影響，不畫）
    s = pd.concat([h.iloc[1:4], h[(h.彈性類型 == "路線選擇｜DDD") & (h.車種 != "大客車")],
                   h[(h.路段 == "全國道主線") & (h.車種.isin(["全車種", "小客車"]))], h.iloc[4:5], h.iloc[0:1]])
    lab = []
    for r in s.itertuples():
        if r.路段 == "全國道主線":
            lab.append(f"05:00 時段移轉｜{r.車種}")
        elif r.彈性類型 == "路線選擇｜DDD":
            lab.append(f"路線 DDD｜{r.車種 if r.車種 != '全車種' else r.時段}")
        elif r.彈性類型.startswith("外部參照"):
            lab.append("國5 試辦（交通部公布值換算）")
        elif r.彈性類型.startswith("建議"):
            lab.append("★ 建議模擬值（綜合判斷）")
        else:
            lab.append("路線 全車種｜" + r.彈性類型.split("｜")[1])
    fig, ax = plt.subplots(figsize=(8.5, 0.42 * len(s) + 1.6))
    yy = np.arange(len(s))[::-1]
    col = []
    for r in s.itertuples():
        col.append(C2 if r.路段 == "全國道主線" else C3 if r.彈性類型.startswith("外部") else
                   INK if r.彈性類型.startswith("建議") else C4 if "｜DID" in r.彈性類型 or "走廊" in r.彈性類型
                   or "扣除夜間" in r.彈性類型 else C1)
    ax.hlines(yy, s.下限, s.上限, color=col, lw=3, alpha=0.45)
    ax.scatter(s.估計值, yy, color=col, s=40, zorder=3)
    ax.axvline(0, color=INK2, lw=1)
    for xv in (-0.1, -0.3, -0.5):
        ax.axvline(xv, color="#bbbbbb", lw=1, ls="--")
    ax.set_yticks(yy); ax.set_yticklabels(lab, fontsize=9)
    ax.set_xlabel("彈性（點＝估計值，線段＝95% 信賴區間）；虛線為 C 的暫定值 −0.1／−0.3／−0.5")
    ax.set_title("圖 B8　價格彈性估計彙整")
    save(fig, "B_fig8_elasticity.png")
    return h


def main():
    g = gantry_groups()
    print(g.group.value_counts().to_dict(), g.group_alt.value_counts().to_dict())
    v, rest = load_hourly(g)
    m, rv, rp, pl, es, p_perm = design_route(v, g, rest)
    jd, rs = design_rd(g)
    handoff(m, rv, rp, rs)


if __name__ == "__main__":
    main()
