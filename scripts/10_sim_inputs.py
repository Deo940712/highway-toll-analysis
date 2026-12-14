"""C 步驟六之一：把 A 的資料整理成情境模擬的輸入（data/processed/sim/）。

輸入（A、B 已交付，不修改）：
  outputs/tables/B_segment_profile.csv、B_shift_capacity.csv、B_elasticity_results.csv（B，有就用）
  data/processed/baseline.parquet        門架 × 日別 × 星期 × 15 分鐘 × 車種
  data/processed/tdcs/m03a_1h、m05a_1h    逐日小時流量、車速（估容量、暫定瓶頸）
  data/processed/tdcs/gantry.parquet、calendar_used.parquet
  data/processed/etc_tidy.parquet、etc_monthly.parquet（收入校正、方案 C 車輛日分布）
輸出：
  sim/baseline_hourly.parquet  路段 × 方向 × 日型 × 小時 × 車種：volume（輛／時）、speed
  sim/segments.parquet         路段長度、估計容量、自由車速
  sim/bottlenecks_provisional.parquet   暫定瓶頸表（沒有 B 的輸出時才使用）
  sim/bottlenecks_B.parquet    B 的瓶頸格（B_segment_profile 重現率達門檻）＋承接比例（B_shift_capacity）
  sim/elasticity_B.csv         B_elasticity_results 的「建議模擬值」列
  sim/vehicle_days.parquet     方案 C：各車種每車每日累計里程分布（由報表推估）
  sim/calibration.json         收入係數與基準檢核數字
執行：python -I scripts/10_sim_inputs.py
"""
import json
import sys
from pathlib import Path

from statistics import NormalDist

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")   # Windows 主控台預設 cp950，印不出部分符號
from simlib import config as C  # noqa: E402

P = C.PROCESSED
C.SIM_DIR.mkdir(parents=True, exist_ok=True)
pcu = pd.Series(C.PCU)

# ------------------------------------------------------------------ 1. 路段
gantry = pd.read_parquet(P / "tdcs" / "gantry.parquet")
g = gantry[gantry.road.isin(C.ROADS) & ~gantry.is_ramp].set_index("gantry_id")

base = pd.read_parquet(P / "baseline.parquet")
base = base[base.road.isin(C.ROADS) & base.segment_to.notna() & (base.vehicle_type != 0)
            & base.gantry_id.isin(g.index) & base.segment_to.isin(g.index)]

seg = base[["road", "direction", "gantry_id", "segment_to"]].drop_duplicates("gantry_id").copy()
seg["km_from"] = seg.gantry_id.map(g.km)
seg["km_to"] = seg.segment_to.map(g.km)
seg["length_km"] = (seg.km_to - seg.km_from).abs().round(2)
seg = seg[seg.length_km > 0]
seg["segment_id"] = [f"{r} {a:.1f}–{b:.1f}K" for r, a, b in zip(seg.road, seg.km_from, seg.km_to)]

# ------------------------------------------------------------------ 2. 基準：15 分鐘 → 小時，星期以 n_days 加權
b = base[base.gantry_id.isin(seg.gantry_id)].copy()
b["hour"] = b.time_slot.str[:2].astype(int)
b["inv"] = np.where(b.mean_speed_kmh > 0, b.mean_volume / b.mean_speed_kmh, np.nan)
b["vs"] = np.where(b.inv.notna(), b.mean_volume, 0.0)          # 有車速的交通量（算調和平均用）
k = ["gantry_id", "direction", "day_type", "weekday", "hour", "vehicle_type"]
h = b.groupby(k, as_index=False).agg(volume=("mean_volume", "sum"), inv=("inv", "sum"),
                                     vs=("vs", "sum"),
                                     n_days=("n_days", "max"), n_speed_days=("n_speed_days", "max"))
h["speed"] = np.where(h.inv > 0, h.vs / h.inv, np.nan)        # 交通量加權調和平均
h["wv"] = h.volume * h.n_days
h["ws"] = h.vs * h.n_speed_days
h["wi"] = h.inv * h.n_speed_days
k2 = ["gantry_id", "direction", "day_type", "hour", "vehicle_type"]
hb = h.groupby(k2, as_index=False).agg(wv=("wv", "sum"), n=("n_days", "sum"), ws=("ws", "sum"), wi=("wi", "sum"))
hb["volume"] = hb.wv / hb.n
hb["speed"] = np.where(hb.wi > 0, hb.ws / hb.wi, np.nan)
hb = hb.merge(seg[["gantry_id", "segment_id"]], on="gantry_id")
hb = hb[["segment_id", "direction", "day_type", "hour", "vehicle_type", "volume", "speed"]]
hb["vehicle_type"] = hb.vehicle_type.astype(int)

# ------------------------------------------------------------------ 3. 容量與自由車速（逐日小時資料）
cal = pd.read_parquet(P / "tdcs" / "calendar_used.parquet")[["date", "day_type"]]
cal["date"] = pd.to_datetime(cal.date)
m3 = pd.read_parquet(P / "tdcs" / "m03a_1h", columns=["ts", "gantry_id", "vehicle_type", "volume"])
m3 = m3[m3.gantry_id.isin(seg.gantry_id)]
m3["pcu"] = m3.volume * m3.vehicle_type.map(pcu)
flow = m3.groupby(["gantry_id", "ts"], observed=True).pcu.sum().rename("pcu_flow")

m5 = pd.read_parquet(P / "tdcs" / "m05a_1h", columns=["ts", "gantry_from", "gantry_to", "is_mainline",
                                                       "vehicle_type", "volume", "speed_kmh"])
m5 = m5[m5.is_mainline & m5.gantry_from.isin(seg.gantry_id) & (m5.speed_kmh > 0) & (m5.volume > 0)]
m5["inv"] = m5.volume / m5.speed_kmh
sp = m5.groupby(["gantry_from", "ts"], observed=True).agg(v=("volume", "sum"), i=("inv", "sum"))
sp = (sp.v / sp.i).rename("speed")
sp.index.names = ["gantry_id", "ts"]
fs = flow.to_frame().join(sp, how="left").reset_index()

def capacity(d):
    cong = d[d.speed < C.CONGESTED_SPEED]
    if len(cong):   # 曾經壅塞：壅塞前後的最大流量接近容量
        return pd.Series(dict(capacity_pcu=d.pcu_flow.max(), cap_method="曾壅塞：觀測最大流量"))
    return pd.Series(dict(capacity_pcu=d.pcu_flow.max() / C.UNCONGESTED_CAP_UTIL,
                          cap_method=f"未壅塞：最大流量÷{C.UNCONGESTED_CAP_UTIL}"))

cap = fs.groupby("gantry_id").apply(capacity, include_groups=False)
free = fs.groupby("gantry_id").speed.quantile(C.FREE_SPEED_PCTL).rename("free_speed")
seg = seg.merge(cap, left_on="gantry_id", right_index=True).merge(free, left_on="gantry_id", right_index=True)
seg = seg[["segment_id", "direction", "road", "gantry_id", "segment_to", "km_from", "km_to", "length_km",
           "capacity_pcu", "cap_method", "free_speed"]].sort_values(["road", "direction", "km_from"])

# ------------------------------------------------------------------ 4. 暫定瓶頸表（逐日壅塞的重現率）
fs = fs.assign(date=fs.ts.dt.normalize(), hour=fs.ts.dt.hour).merge(cal, on="date")
fs["congested"] = fs.speed < C.CONGESTED_SPEED
rec = fs.dropna(subset=["speed"]).groupby(["gantry_id", "day_type", "hour"]).congested.mean().rename("recurrence").reset_index()
bott = rec[rec.recurrence >= C.PROVISIONAL_MIN_RECURRENCE].merge(seg[["gantry_id", "segment_id", "direction"]], on="gantry_id")
bott = bott[["segment_id", "direction", "day_type", "hour", "recurrence"]].round({"recurrence": 3})

# ------------------------------------------------------------------ 5. 收入校正與基準檢核
t = pd.read_parquet(P / "etc_tidy.parquet")
t = t[~t.is_annual_detail & (t.roc_year == C.BASE_YEAR_ROC) & (t.month == 0)]
mon = pd.read_parquet(P / "etc_monthly.parquet")
yr = mon[mon.is_annual & (mon.roc_year == C.BASE_YEAR_ROC)].iloc[0]

v050 = t[(t.table_id == "252201050") & (t.measure == "延車公里") & (t.road == "全線") & (t.subset == "計")]
major_rate = {"小型車": C.RATES[31], "大型車": C.RATES[41], "聯結車": C.RATES[5]}
gross = sum(v050[v050.vehicle_minor == m].value.sum() * r for m, r in major_rate.items())
factor = yr.revenue / gross    # 實收 ÷（延車公里 × 牌價）：反映 20 公里免費、長途折扣、eTag 優惠
v050r = t[(t.table_id == "252201050") & (t.measure == "延車公里") & t.road.isin(C.ROADS)
          & (t.direction == "雙向") & (t.vehicle_minor == "總計") & (t.subset == "計")]
report_vkt = v050r.value.sum()

sim_vkt = (hb.merge(seg[["segment_id", "direction", "length_km"]], on=["segment_id", "direction"])
           .assign(x=lambda d: d.volume * d.length_km * d.day_type.map(C.DAYS_PER_YEAR)).x.sum())

# ------------------------------------------------------------------ 6. 方案 C：每車每日累計里程分布（由表 071 推估）
v071 = t[(t.table_id == "252201071") & (t.period_type == "收費期間") & (t.road == "全線")]
toll_days = yr.toll_days

def trunc_exp_quantiles(mean, hi, q):
    """[0, hi] 上的截斷指數分布，平均值 ＝ mean；回傳分位點。"""
    def m(lam):
        return hi / 2 if abs(lam) < 1e-9 else 1 / lam - hi / np.expm1(lam * hi)
    lo_l, hi_l = -5.0, 5.0          # m(lam) 隨 lam 遞減
    for _ in range(200):
        mid = (lo_l + hi_l) / 2
        lo_l, hi_l = (mid, hi_l) if m(mid) > mean else (lo_l, mid)
    lam = (lo_l + hi_l) / 2
    if abs(lam) < 1e-9:
        return q * hi
    return -np.log1p(-q * -np.expm1(-lam * hi)) / lam

rows, check_c = [], []
qq = (np.arange(C.C_POINTS) + 0.5) / C.C_POINTS
for name, vt in C.REPORT_VEHICLE.items():
    x = v071[v071.vehicle_minor == name]
    n_all = x[(x.measure == "車輛日數") & (x.subset == "計")].value.sum()
    n_u = x[(x.measure == "車輛日數") & (x.subset == "未達20公里")].value.sum()
    k_all = x[(x.measure == "延車公里") & (x.subset == "計")].value.sum()
    k_u = x[(x.measure == "延車公里") & (x.subset == "未達20公里")].value.sum()
    mean_u, mean_o = k_u / n_u, (k_all - k_u) / (n_all - n_u)
    n_pts_u = int(round(C.C_POINTS * n_u / n_all))
    q_u = (np.arange(n_pts_u) + 0.5) / n_pts_u
    km_u = trunc_exp_quantiles(mean_u, C.FREE_KM, q_u)
    n_pts_o = C.C_POINTS - n_pts_u
    z = np.array([NormalDist().inv_cdf(p) for p in (np.arange(n_pts_o) + 0.5) / n_pts_o])
    s = C.C_OVER20_SIGMA
    ln = np.exp(s * z - s * s / 2)                    # 平均為 1 的對數常態
    km_o = C.FREE_KM + (mean_o - C.FREE_KM) * ln / ln.mean()
    km = np.concatenate([km_u, km_o])
    w = np.concatenate([np.full(n_pts_u, n_u / n_pts_u), np.full(n_pts_o, (n_all - n_u) / n_pts_o)]) / toll_days
    rows.append(pd.DataFrame(dict(vehicle_type=vt, daily_km=km.round(2), vehicles_per_day=w)))
    check_c.append(dict(車種=name, 車輛日數=n_all, 未達20公里占比=round(n_u / n_all, 4),
                        未達20公里平均里程=round(mean_u, 2), 達20公里以上平均里程=round(mean_o, 2)))
vd = pd.concat(rows, ignore_index=True)

# ------------------------------------------------------------------ B 的瓶頸表與彈性
def b_inputs(seg):
    """B 的輸出 → 本程式格式。B 的 seg 為「起點門架→下游門架」，以起點門架對應 segment_id。"""
    if not (C.B_PROFILE.exists() and C.B_ELASTICITY_RESULTS.exists()):
        return None, None
    key = seg.set_index("gantry_id")[["segment_id", "direction"]]
    prof = pd.read_csv(C.B_PROFILE, encoding="utf-8-sig")
    prof = prof[prof.rec >= prof.day_type.map(C.B_REC_CUT) - 1e-9]
    prof["gantry_id"] = prof.seg.str.split("→").str[0]
    sc = pd.read_csv(C.B_SHIFT, encoding="utf-8-sig")[["seg", "day_type", "room_share_of_peak"]]
    b = (prof.drop(columns=["direction"]).merge(sc, on=["seg", "day_type"], how="left")
         .merge(key, left_on="gantry_id", right_index=True))      # 國1高架不在分析範圍，自然排除
    b = b.rename(columns={"rec": "recurrence", "room_share_of_peak": "room_share"})
    b["room_share"] = b.room_share.fillna(0.0)
    b = b[["segment_id", "direction", "day_type", "hour", "recurrence", "room_share", "seg"]]
    er = pd.read_csv(C.B_ELASTICITY_RESULTS, encoding="utf-8-sig")
    r = er[er["彈性類型"].astype(str).str.contains(C.B_ELASTICITY_ROW)].iloc[0]
    el = pd.DataFrame([dict(segment_id="ALL", period="ALL", vehicle_type="ALL",
                            lower=r["下限"], estimate=r["估計值"], upper=r["上限"])])
    return b, el


bott_b, el_b = b_inputs(seg)
for f in ["bottlenecks_B.parquet", "elasticity_B.csv"]:
    (C.SIM_DIR / f).unlink(missing_ok=True)
if bott_b is not None:
    bott_b.to_parquet(C.SIM_DIR / "bottlenecks_B.parquet", index=False)
    el_b.to_csv(C.SIM_DIR / "elasticity_B.csv", index=False, encoding="utf-8-sig")

# ------------------------------------------------------------------ 寫檔
hb.to_parquet(C.SIM_DIR / "baseline_hourly.parquet", index=False)
seg.to_parquet(C.SIM_DIR / "segments.parquet", index=False)
bott.to_parquet(C.SIM_DIR / "bottlenecks_provisional.parquet", index=False)
vd.to_parquet(C.SIM_DIR / "vehicle_days.parquet", index=False)
calib = dict(
    base_year_roc=C.BASE_YEAR_ROC,
    revenue_factor=round(float(factor), 4),
    actual_revenue=float(yr.revenue),
    actual_vehicle_days_toll=float(yr.vehicle_days_toll),
    toll_days=float(toll_days),
    report_vkt_roads=float(report_vkt),
    sim_vkt_roads=float(sim_vkt),
    vehicle_day_summary=check_c,
)
(C.SIM_DIR / "calibration.json").write_text(json.dumps(calib, ensure_ascii=False, indent=2), encoding="utf-8")

print(f"路段 {len(seg)} 段（{'、'.join(C.ROADS)}，雙向）；基準 {len(hb):,} 列")
print(f"容量估計：{seg.cap_method.value_counts().to_dict()}")
print(f"暫定瓶頸 {len(bott)} 格（重現率 ≥ {C.PROVISIONAL_MIN_RECURRENCE}）：{bott.day_type.value_counts().to_dict()}")
if bott_b is not None:
    print(f"B 瓶頸 {len(bott_b)} 格：{bott_b.day_type.value_counts().to_dict()}；"
          f"B 彈性 估計 {el_b.estimate[0]:+g}（{el_b.lower[0]:+g}～{el_b.upper[0]:+g}）")
else:
    print("沒有 B 的輸出（outputs/tables/B_*.csv），11 會用暫定瓶頸表與暫定彈性")
print(f"收入係數 ＝ 實收 {yr.revenue / 1e8:.1f} 億 ÷ 牌價收入 {gross / 1e8:.1f} 億 ＝ {factor:.3f}")
print(f"延車公里：模擬路段年化 {sim_vkt / 1e8:.1f} 億 ／ 報表 {'、'.join(C.ROADS)} {report_vkt / 1e8:.1f} 億 ＝ {sim_vkt / report_vkt:.3f}")
print(pd.DataFrame(check_c).to_string(index=False))
print(f"輸出：{C.SIM_DIR}")
