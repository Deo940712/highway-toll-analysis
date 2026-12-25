"""步驟六：調價優先順序與情境模擬的核心函式。"""
import json

import numpy as np
import pandas as pd
from . import config as C

KEY = ["segment_id", "direction", "day_type", "hour"]
GRP = ["segment_id", "direction", "day_type"]


# ---------------------------------------------------------------- 讀檔
def _read(folder, name):
    for ext, fn in ((".parquet", pd.read_parquet), (".csv", pd.read_csv)):
        p = folder / (name + ext)
        if p.exists():
            return fn(p)
    return None


def _to_segment(df, seg):
    """B 的表若以門架編號（gantry_id）標示路段，換成本程式的 segment_id。"""
    if df is None or "segment_id" in df.columns or "gantry_id" not in df.columns:
        return df
    m = seg.set_index("gantry_id")[["segment_id", "direction"]]
    out = df.drop(columns=[c for c in ["direction"] if c in df.columns]).merge(m, left_on="gantry_id", right_index=True)
    return out.drop(columns="gantry_id")


def load_inputs():
    """讀 10 產生的模擬輸入。瓶頸表、彈性表的來源依序：data/processed/B/（手動覆寫）
    → sim/*_B（10 由 B 的 outputs/tables/B_*.csv 轉成）→ 暫定版本。
    回傳 (資料 dict, 暫定項目清單)。暫定項目會標在圖上。"""
    if not (C.SIM_DIR / "baseline_hourly.parquet").exists():
        raise SystemExit("找不到 data/processed/sim/，請先執行 python -I scripts/10_sim_inputs.py")
    d = {"baseline": pd.read_parquet(C.SIM_DIR / "baseline_hourly.parquet"),
         "segments": pd.read_parquet(C.SIM_DIR / "segments.parquet"),
         "vehicle_days": pd.read_parquet(C.SIM_DIR / "vehicle_days.parquet"),
         "calibration": json.loads((C.SIM_DIR / "calibration.json").read_text(encoding="utf-8"))}
    provisional = []
    b = _read(C.B_BOTTLENECKS.parent, C.B_BOTTLENECKS.name)
    if b is None:
        b = _read(C.SIM_DIR, "bottlenecks_B")
    if b is None:
        b = pd.read_parquet(C.SIM_DIR / "bottlenecks_provisional.parquet")
        provisional.append("暫定瓶頸表")
    d["bottlenecks"] = _to_segment(b, d["segments"])
    e = _read(C.B_ELASTICITY.parent, C.B_ELASTICITY.name)
    if e is None:
        e = _read(C.SIM_DIR, "elasticity_B")
    if e is not None and "gantry_id" in e.columns:
        e = e.copy()
        e["segment_id"] = e.gantry_id.map(d["segments"].set_index("gantry_id").segment_id).fillna(e.gantry_id)
    d["elasticity"] = e
    if e is None:
        provisional.append("暫定彈性")
    d["baseline"]["pcu"] = d["baseline"].vehicle_type.map(C.PCU)
    C.REVENUE_FACTOR = d["calibration"]["revenue_factor"]
    return d, provisional


# ---------------------------------------------------------------- 彈性
class Elasticity:
    """查表：依 路段 → 時段(peak/offpeak) → 車種 找最精確的一列，找不到就退回 ALL。"""

    def __init__(self, table=None, constant=None, col="estimate"):
        self.const, self.col = constant, col
        if table is not None:
            t = table.copy()
            for c in ["segment_id", "period", "vehicle_type"]:
                t[c] = t[c].astype(str)
            self.idx = {(r.segment_id, r.period, r.vehicle_type): getattr(r, col) for r in t.itertuples()}

    def get(self, seg, period, vt):
        if self.const is not None:
            return self.const
        for k in [(seg, period, str(vt)), (seg, period, "ALL"), (seg, "ALL", str(vt)), (seg, "ALL", "ALL"),
                  ("ALL", period, str(vt)), ("ALL", period, "ALL"), ("ALL", "ALL", str(vt)), ("ALL", "ALL", "ALL")]:
            if k in self.idx:
                return self.idx[k]
        if period == "ALL":   # 方案 C 以全日計算：沒有全日彈性時，取尖峰與離峰的平均
            return (self.get(seg, "peak", vt) + self.get(seg, "offpeak", vt)) / 2
        raise KeyError(f"彈性表找不到 {seg}/{period}/{vt}，請在 elasticity 加一列 ALL")


def elasticity_cases(table):
    """B 的彈性表還沒來 → 三組暫定值；來了 → 下限／估計值／上限。順序：最不敏感 → 最敏感。"""
    if table is None:
        return {f"暫定彈性 {e:+g}": Elasticity(constant=e)
                for e in sorted(C.PROVISIONAL_ELASTICITIES, reverse=True)}
    one = table[(table.segment_id.astype(str) == "ALL") & (table.period.astype(str) == "ALL")
                & (table.vehicle_type.astype(str) == "ALL")]
    v = (lambda c: f" {float(one[c].iloc[0]):+g}".replace("+0", "0")) if len(table) == 1 and len(one) else (lambda c: "")
    return {f"彈性上限{v('upper')}": Elasticity(table, col="upper"),
            f"彈性估計值{v('estimate')}": Elasticity(table, col="estimate"),
            f"彈性下限{v('lower')}": Elasticity(table, col="lower")}


# ---------------------------------------------------------------- 基準
def bpr(x, a, b):
    return 1 + a * np.power(np.clip(x, 0, None), b)


def cells(base, seg):
    """彙整成 路段×方向×日型×時段 一格：pcu、v/c、車速（流量加權）。"""
    b = base.assign(pcu_flow=base.volume * base.pcu, sv=base.speed * base.volume)
    g = b.groupby(KEY, as_index=False).agg(pcu_flow=("pcu_flow", "sum"), volume=("volume", "sum"), sv=("sv", "sum"))
    g["speed"] = g.sv / g.volume.replace(0, np.nan)
    g = g.drop(columns="sv").merge(seg, on=["segment_id", "direction"])
    g["vc"] = g.pcu_flow / g.capacity_pcu
    return g


def calibrate_bpr(cell):
    """以基準資料擬合 BPR 參數（格點搜尋），回傳 a, b, R²。"""
    if not C.FIT_BPR:
        return C.BPR_ALPHA, C.BPR_BETA, np.nan
    d = cell.dropna(subset=["speed"])
    y = d.speed.values
    best = (np.inf, C.BPR_ALPHA, C.BPR_BETA)
    for a in np.arange(0.05, 3.01, 0.05):
        for b in np.arange(1.0, 10.01, 0.25):
            sse = np.sum((y - d.free_speed.values / bpr(d.vc.values, a, b)) ** 2)
            if sse < best[0]:
                best = (sse, a, b)
    r2 = 1 - best[0] / np.sum((y - y.mean()) ** 2)
    return round(best[1], 2), round(best[2], 2), round(r2, 3)


# ---------------------------------------------------------------- 優先順序
def _minmax(s):
    rng = s.max() - s.min()
    return (s - s.min()) / rng if rng > 0 else s * 0 + 0.5


def priority(cell, bott, elast, weights=None):
    """三項指標標準化（0–1）後加權：壅塞重現率、價格敏感度 |彈性|、前後時段的剩餘容量。"""
    w = weights or C.WEIGHTS
    flagged = set(map(tuple, bott[KEY].values))
    vc = cell.set_index(KEY).vc
    rows = []
    for r in bott.itertuples():
        spare = []
        for dh in range(-C.SHIFT_WINDOW, C.SHIFT_WINDOW + 1):
            k = (r.segment_id, r.direction, r.day_type, r.hour + dh)
            if dh and k not in flagged and k in vc.index:
                spare.append(max(0.0, C.TARGET_VC_MAX - vc[k]))
        rows.append(dict(segment_id=r.segment_id, direction=r.direction, day_type=r.day_type, hour=r.hour,
                         recurrence=r.recurrence,
                         sensitivity=abs(elast.get(r.segment_id, "peak", 31)),
                         # B 的瓶頸表附有承接比例（room_share_of_peak）就用 B 的，與第七章一致
                         spare=getattr(r, "room_share", None) if hasattr(r, "room_share")
                         else (np.mean(spare) if spare else 0.0)))
    p = pd.DataFrame(rows)
    for k in w:
        p[k + "_n"] = _minmax(p[k])
        p[k + "_contrib"] = w[k] * p[k + "_n"]
    p["score"] = sum(p[k + "_contrib"] for k in w)
    p = p.sort_values("score", ascending=False).reset_index(drop=True)
    p["rank"] = p.index + 1
    return p


def weight_sensitivity(cell, bott, elast, top=10):
    base = priority(cell, bott, elast)
    ref = base.set_index(KEY)["rank"]
    top_ref = set(map(tuple, base.head(top)[KEY].values))
    out = []
    for name, w in C.WEIGHT_TESTS.items():
        p = priority(cell, bott, elast, w).set_index(KEY)["rank"]
        rho = ref.rank().corr(p.reindex(ref.index).rank())   # 名次的 Pearson 相關＝Spearman 等級相關，免裝 scipy
        top_p = set(p.sort_values().head(top).index)
        out.append({"權重組合": name, "與預設之等級相關": round(rho, 3), f"前{top}名重疊數": len(top_ref & top_p)})
    return pd.DataFrame(out)


# ---------------------------------------------------------------- 方案的價格變化
def price_changes(scenario, cell, bott, prio):
    """回傳每一格的價格變化率 p（相對現行費率）與時段別 period。"""
    df = cell[KEY + ["vc"]].copy()
    flagged = set(map(tuple, bott[KEY].values))
    df["period"] = ["peak" if k in flagged else "offpeak" for k in map(tuple, df[KEY].values)]
    df["p"] = 0.0
    if scenario == "A":
        top = set(map(tuple, prio.head(C.A_TOP_N)[KEY].values))
        df.loc[[k in top for k in map(tuple, df[KEY].values)], "p"] = C.A_PEAK_SURCHARGE
    elif scenario == "B":
        has_b = set(map(tuple, bott[GRP].values))
        in_grp = np.array([k in has_b for k in map(tuple, df[GRP].values)])
        off = in_grp & (df.period == "offpeak") & (df.vc < C.B_OFFPEAK_VC) & df.hour.isin(C.B_OFFPEAK_HOURS)
        df.loc[off, "p"] = C.B_OFFPEAK_DISCOUNT
        df.loc[(df.period == "peak") & (df.day_type == "連續假期"), "p"] = C.B_HOLIDAY_SURCHARGE
    return df.drop(columns="vc")


# ---------------------------------------------------------------- 模擬（方案 A／B：路段層級）
def simulate(base, seg, pchg, elast, a, b):
    df = base.merge(pchg, on=KEY, how="left").fillna({"p": 0.0, "period": "offpeak"})
    lut = {k: elast.get(*k) for k in set(zip(df.segment_id, df.period, df.vehicle_type))}
    df["e"] = [lut[k] for k in zip(df.segment_id, df.period, df.vehicle_type)]
    df["v_own"] = (df.volume * (1 + df.e * df.p)).clip(lower=0)
    df["lost"] = (df.volume - df.v_own).clip(lower=0)
    df["shift_in"] = 0.0
    cap = seg.set_index(["segment_id", "direction"]).capacity_pcu

    # 流失車流的 SHIFT_SHARE 移到前後 SHIFT_WINDOW 小時內「未加價」且有剩餘容量的時段
    df = df.sort_values(KEY + ["vehicle_type"]).reset_index(drop=True)
    for (s, d, day), g in df.groupby(GRP):
        c = cap[(s, d)] * C.TARGET_VC_MAX
        h_pcu = (g.v_own * g.pcu).groupby(g.hour).sum().reindex(range(24), fill_value=0).values.copy()
        h_p = g.groupby("hour").p.first().reindex(range(24), fill_value=0).values
        for h in np.argsort(-h_pcu):
            src = g[(g.hour == h) & (g.lost > 0)]
            if src.empty:
                continue
            want = C.SHIFT_SHARE * (src.lost * src.pcu).sum()
            tgt = [t for t in range(h - C.SHIFT_WINDOW, h + C.SHIFT_WINDOW + 1)
                   if 0 <= t < 24 and t != h and h_p[t] <= 0]
            spare = np.array([max(0.0, c - h_pcu[t]) for t in tgt])
            if spare.sum() <= 0:
                continue
            got = min(want, spare.sum())
            mix = (src.lost * src.pcu) / (src.lost * src.pcu).sum()        # 移轉車流的車種組成
            for t, sp in zip(tgt, spare):
                add_pcu = got * sp / spare.sum()
                h_pcu[t] += add_pcu
                for vt, m in zip(src.vehicle_type, mix):
                    idx = g.index[(g.hour == t) & (g.vehicle_type == vt)]
                    df.loc[idx, "shift_in"] += add_pcu * m / C.PCU[vt]
    df["v_new"] = df.v_own + df.shift_in
    df["rate"] = df.vehicle_type.map(C.RATES)
    df = df.merge(seg[["segment_id", "direction", "length_km"]], on=["segment_id", "direction"])
    df["days"] = df.day_type.map(C.DAYS_PER_YEAR)
    df["rev0"] = df.volume * df.length_km * df.rate * C.REVENUE_FACTOR * df.days
    df["rev1"] = df.v_new * df.length_km * df.rate * (1 + df.p) * C.REVENUE_FACTOR * df.days

    c0 = cells(base, seg)
    c1 = cells(df.assign(volume=df.v_new).drop(columns=["length_km"]), seg)
    cc = c0.merge(c1[KEY + ["vc", "volume"]], on=KEY, suffixes=("0", "1"))
    cc["speed1"] = cc.speed * bpr(cc.vc0, a, b) / bpr(cc.vc1, a, b)
    cc = cc.merge(pchg, on=KEY, how="left")
    return df, cc


def _group_stats(g, prefix):
    """一組格子（瓶頸時段或加價時段）的流量變化率與流量加權平均車速，以全年天數加權。"""
    if g.empty:
        return {}
    w = g.day_type.map(C.DAYS_PER_YEAR)
    ok = g.speed.notna() & g.speed1.notna()
    return {f"{prefix}流量變化率": round((g.volume1 * w).sum() / (g.volume0 * w).sum() - 1, 4),
            f"{prefix}平均車速_現行": round(np.average(g.speed[ok], weights=(g.volume0 * w)[ok]), 1),
            f"{prefix}平均車速_方案": round(np.average(g.speed1[ok], weights=(g.volume1 * w)[ok]), 1)}


def summarize(df, cc, label, case):
    # 加價流失、但沒有移到相鄰時段的車次（改道或取消），以年平均每日計
    lost_day = ((df.lost - df.shift_in) * df.days).sum() / sum(C.DAYS_PER_YEAR.values())
    out = dict(方案=label, 彈性情境=case,
               年收入_億元=round(df.rev1.sum() / 1e8, 2),
               收入變化率=round(df.rev1.sum() / df.rev0.sum() - 1, 4))
    out.update(_group_stats(cc[cc.period == "peak"], "瓶頸時段"))   # 全部瓶頸時段（含未調價者）
    out.update(_group_stats(cc[cc.p > 0], "加價時段"))              # 實際加價的格子
    out.update({f"vc超過{C.TARGET_VC_MAX}格數_現行": int((cc.vc0 > C.TARGET_VC_MAX).sum()),
                f"vc超過{C.TARGET_VC_MAX}格數_方案": int((cc.vc1 > C.TARGET_VC_MAX).sum()),
                "每日改道或取消車次": round(lost_day)})
    return out


def fairness_vehicle(df, label, case):
    g = df.assign(vkm0=df.volume * df.length_km * df.days, vkm1=df.v_new * df.length_km * df.days)
    r = g.groupby("vehicle_type").agg(rev0=("rev0", "sum"), rev1=("rev1", "sum"), vkm0=("vkm0", "sum"), vkm1=("vkm1", "sum"))
    out = pd.DataFrame({
        "方案": label, "彈性情境": case, "車種": r.index.map(C.VEHICLE_NAMES),
        "每車公里負擔_現行": (r.rev0 / r.vkm0).round(3).values,
        "每車公里負擔_方案": (r.rev1 / r.vkm1).round(3).values,
        # 變化率以未進位的負擔計算；先進位到小數 3 位再相除，誤差會與變化率本身（約 0.1%）一樣大
        "負擔變化率": ((r.rev1 / r.vkm1) / (r.rev0 / r.vkm0) - 1).round(4).values,
    })
    out = out.set_index("車種").loc[[C.VEHICLE_NAMES[v] for v in C.VEHICLE_NAMES if v in r.index]].reset_index()
    out = out[["方案", "彈性情境", "車種", "每車公里負擔_現行", "每車公里負擔_方案", "負擔變化率"]]
    return out


# ---------------------------------------------------------------- 方案 C：車輛日（或旅次近似）
def c_base_revenue(units, days):
    """現行制度（20 公里免費）下的模型年收入，用來和報表實收比對。"""
    return (units.n * toll(units.km, units.vehicle_type, C.FREE_KM)).sum() * days


def c_units(d):
    """方案 C 的計算單位：每車每日累計里程（車輛日）。"""
    v = d["vehicle_days"]
    return pd.DataFrame({"vehicle_type": v.vehicle_type, "km": v.daily_km, "n": v.vehicles_per_day})


def toll(dist, vt, free_km):
    """每車每日通行費：前 free_km 免費，200 公里以上部分打折。dist 應為每車每日累計里程。"""
    r = vt.map(C.RATES)
    near = np.clip(np.minimum(dist, C.LONG_KM) - free_km, 0, None)
    far = np.clip(dist - C.LONG_KM, 0, None) * C.LONG_DISCOUNT
    return r * (near + far)


def simulate_c(units, elast, label, case, rate_factor=1.0, days=365, factor=1.0):
    """units：c_units() 的結果。rate_factor：每公里費率倍數（<1 表示降費率，用來維持收入不變）。
    days：全年收費天數；factor：把模型收入校正到報表實收的係數（只影響金額，不影響變化率）。"""
    t = units.copy()
    t["toll0"] = toll(t.km, t.vehicle_type, C.FREE_KM)
    t["toll1"] = toll(t.km, t.vehicle_type, C.C_NEW_FREE_KM) * rate_factor
    # 原本免費的單位無法算通行費變化率，改用廣義成本（通行費＋時間成本）的變化率
    gc0 = t.toll0 + t.vehicle_type.map(C.VOT) * t.km / C.TRIP_SPEED
    t["p"] = (t.toll1 - t.toll0) / gc0
    t["e"] = [elast.get("ALL", "ALL", v) for v in t.vehicle_type]
    t["n1"] = (t.n * (1 + t.e * t.p)).clip(lower=0)
    rev0 = (t.n * t.toll0).sum() * days * factor
    rev1 = (t.n1 * t.toll1).sum() * days * factor
    summ = dict(方案=label, 彈性情境=case, 年收入_億元=round(rev1 / 1e8, 2),
                收入變化率=round(rev1 / rev0 - 1, 4),
                年增收_億元=round((rev1 - rev0) / 1e8, 2),
                每日改道或取消車次=round((t.n - t.n1).sum()))
    t["距離"] = pd.cut(t.km, C.DIST_BINS, labels=C.DIST_LABELS, right=True)
    g = t.groupby("距離", observed=True).apply(lambda x: pd.Series(dict(
        每日數量_現行=x.n.sum(), 每日數量_方案=x.n1.sum(),
        平均通行費_現行=np.average(x.toll0, weights=x.n),
        平均通行費_方案=np.average(x.toll1, weights=x.n1) if x.n1.sum() > 0 else np.nan)),
        include_groups=False).reset_index()
    g.insert(0, "彈性情境", case)
    g.insert(0, "方案", label)
    g["平均增加"] = g.平均通行費_方案 - g.平均通行費_現行
    return summ, g.round(2)


def solve_c_rate_factor(units, elast):
    """找出讓方案 C 收入與現行相同的費率倍數（固定點迭代）。"""
    k = 1.0
    for _ in range(50):
        s, _ = simulate_c(units, elast, "", "", k)    # 變化率與天數、係數無關
        k_new = k / (1 + s["收入變化率"])
        if abs(k_new - k) < 1e-5:
            break
        k = k_new
    return round(k, 4)
