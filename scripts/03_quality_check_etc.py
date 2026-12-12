"""步驟二之三：電子收費報表品質檢核。

輸入  data/processed/etc_tidy.parquet
輸出  outputs/tables/etc_qc_checks.csv    每項檢核一列：檢核項目、比較筆數、不一致筆數、最大差異
      outputs/tables/etc_qc_mismatches.csv 不一致明細（供第六章說明原因）

檢核項目
  Q1 完整性：156 個資料夾 × 11 張報表是否齊全
  Q2 缺值與負值
  Q3 12 個月月報加總 = 年報（可加總的指標）
  Q4 年報內各月列 = 該月月報（070–072）
  Q5 階層加總：南下＋北上 = 路線；各路線 = 全線；小型＋大型＋聯結 = 總計；小客＋小貨 = 小型車
  Q6 期間拆分：全部 = 暫停收費期間 ＋ 收費期間（040=041+042、050=051+052、070=071+072）
  Q7 跨表一致：050 延車公里 = 070 延車公里
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
TAB = ROOT / "outputs" / "tables"
RAW = ROOT / "data" / "raw" / "etc_reports"

REL_TOL = 1e-6   # 相對誤差容許值（報表數值為四捨五入後整數或一位小數）
ABS_TOL = 1.0    # 絕對誤差容許值（1 元／1 車公里／1 輛）

checks: list[dict] = []
mism: list[pd.DataFrame] = []


def compare(name: str, desc: str, a: pd.Series, b: pd.Series, label_a: str, label_b: str) -> None:
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    diff = (j["a"] - j["b"]).abs()
    bad = (diff > ABS_TOL) & (diff > REL_TOL * j["b"].abs())
    rel = (diff / j["b"].abs().replace(0, np.nan)).fillna(0)
    checks.append({"check": name, "description": desc, "compared": len(j), "mismatched": int(bad.sum()),
                   "max_abs_diff": float(diff.max()) if len(j) else 0.0,
                   "max_rel_diff": float(rel.max()) if len(j) else 0.0,
                   "lhs": label_a, "rhs": label_b})
    if bad.any():
        m = j[bad].reset_index()
        m.insert(0, "check", name)
        m["abs_diff"] = diff[bad].values
        m["rel_diff"] = rel[bad].values
        mism.append(m)


def main() -> int:
    t = pd.read_parquet(PROC / "etc_tidy.parquet")
    mon = t[~t["is_annual_detail"]]

    # Q1 完整性
    inv = pd.read_csv(TAB / "etc_file_inventory.csv")
    inv = inv[inv["name_kind"] != "unknown"]
    folders = inv.groupby(["roc_year", "month"])["table_id"].nunique()
    checks.append({"check": "Q1", "description": "每個資料夾 11 張報表齊全", "compared": len(folders),
                   "mismatched": int((folders != 11).sum()), "max_abs_diff": 0, "max_rel_diff": 0,
                   "lhs": "資料夾數", "rhs": "11 張"})

    # Q2 缺值與負值
    checks.append({"check": "Q2a", "description": "數值缺值", "compared": len(t),
                   "mismatched": int(t["value"].isna().sum()), "max_abs_diff": 0, "max_rel_diff": 0,
                   "lhs": "value", "rhs": "非空"})
    checks.append({"check": "Q2b", "description": "數值為負", "compared": len(t),
                   "mismatched": int((t["value"] < 0).sum()), "max_abs_diff": 0, "max_rel_diff": 0,
                   "lhs": "value", "rhs": ">= 0"})

    # Q3 月報加總 = 年報
    dims = ["table_id", "measure", "road", "direction", "pay_type", "vehicle_major", "vehicle_minor", "subset"]
    additive = mon[~mon["table_id"].isin(["252201060"])]
    # 030 的繳費類別在 103 年中改版，年報類別只涵蓋 10–12 月 → 只比較總計列
    additive = additive[~((additive["table_id"] == "252201030") & (additive["pay_type"] != "總計"))]
    msum = additive[additive["month"] > 0].groupby(["year"] + dims)["value"].sum(min_count=1)
    ann = additive[additive["month"] == 0].set_index(["year"] + dims)["value"]
    ann = ann[~ann.index.duplicated()]
    for tid in sorted(additive["table_id"].unique()):
        a = msum[msum.index.get_level_values("table_id") == tid]
        b = ann[ann.index.get_level_values("table_id") == tid]
        compare("Q3", f"{tid} 12 個月月報加總 = 年報", a, b, "月報加總", "年報")

    # Q4 年報各月列 = 月報
    det = t[t["is_annual_detail"]].set_index(["year", "month"] + dims)["value"]
    own = mon[mon["month"] > 0].set_index(["year", "month"] + dims)["value"]
    own = own[~own.index.duplicated()]
    compare("Q4", "070–072 年報內各月列 = 該月月報", det[~det.index.duplicated()], own, "年報各月列", "月報")

    # Q5 階層加總（月報與年報都檢查）
    rd = mon[mon["table_id"].isin(["252201040", "252201041", "252201042", "252201050", "252201051", "252201052"])]
    k = ["table_id", "year", "month", "vehicle_major", "vehicle_minor"]
    dir_sum = rd[rd["direction"] != "雙向"].groupby(k + ["road"])["value"].sum()
    road_tot = rd[rd["direction"] == "雙向"].set_index(k + ["road"])["value"]
    compare("Q5a", "南下＋北上 = 路線合計", dir_sum, road_tot[road_tot.index.get_level_values("road") != "全線"],
            "南下＋北上", "路線列")
    roads = rd[(rd["direction"] == "雙向") & (rd["road"] != "全線")].groupby(k)["value"].sum()
    allr = rd[(rd["direction"] == "雙向") & (rd["road"] == "全線")].set_index(k)["value"]
    compare("Q5b", "各路線加總 = 全線", roads, allr, "各路線加總", "全線列")

    vk = ["table_id", "year", "month", "measure", "road", "direction", "pay_type", "subset"]
    veh = mon[mon["table_id"] != "252201060"]
    majors = veh[(veh["vehicle_major"].isin(["小型車", "大型車", "聯結車", "其他"])) &
                 (veh["vehicle_major"] == veh["vehicle_minor"])].groupby(vk)["value"].sum()
    tot = veh[veh["vehicle_major"] == "總計"].set_index(vk)["value"]
    compare("Q5c", "各車種大類加總 = 總計", majors, tot[~tot.index.duplicated()], "車種加總", "總計")
    minors = veh[(veh["vehicle_major"] == "小型車") & (veh["vehicle_minor"] != "小型車")].groupby(vk)["value"].sum()
    small = veh[(veh["vehicle_major"] == "小型車") & (veh["vehicle_minor"] == "小型車")].set_index(vk)["value"]
    compare("Q5d", "小客車＋小貨車 = 小型車", minors, small[~small.index.duplicated()], "小客＋小貨", "小型車")
    pay = mon[(mon["table_id"] == "252201030") & (mon["month"] > 0)]
    pk = ["year", "month", "vehicle_major"]
    compare("Q5e", "030 各繳費類別加總 = 總計（月報）",
            pay[pay["pay_type"] != "總計"].groupby(pk)["value"].sum(),
            pay[pay["pay_type"] == "總計"].set_index(pk)["value"], "類別加總", "總計")

    # Q6 期間拆分
    sk = ["year", "month", "road", "direction", "vehicle_major", "measure", "subset"]
    def ser(tid: str, veh_major_only: bool = True) -> pd.Series:
        x = mon[mon["table_id"] == tid]
        x = x[x["vehicle_major"] == x["vehicle_minor"]] if veh_major_only else x
        return x.groupby(sk)["value"].sum()
    for whole, susp, toll, nm in [("252201040", "252201041", "252201042", "通過輛次"),
                                  ("252201050", "252201051", "252201052", "延車公里"),
                                  ("252201070", "252201071", "252201072", "按日歸戶")]:
        b = ser(whole)
        if whole == "252201070":
            b = b[b.index.get_level_values("measure").isin(["延車公里", "車輛日數"])]
        compare("Q6", f"{nm}：{whole} = {susp}＋{toll}", ser(susp).add(ser(toll), fill_value=0).reindex(b.index),
                b, "暫停＋收費", "全部")

    # Q7 跨表
    a = mon[(mon["table_id"] == "252201050") & (mon["road"] == "全線") & (mon["direction"] == "雙向")] \
        .groupby(["year", "month", "vehicle_major"])["value"].sum()
    b = mon[(mon["table_id"] == "252201070") & (mon["measure"] == "延車公里") & (mon["subset"] == "計") &
            (mon["vehicle_major"] == mon["vehicle_minor"])].groupby(["year", "month", "vehicle_major"])["value"].sum()
    compare("Q7", "050 延車公里 = 070 延車公里", a, b, "050", "070")

    # Q8 月別比例的離群值（中位數 ± 5 倍 MAD，且需偏離 10 個百分點以上）
    m = pd.read_parquet(PROC / "etc_monthly.parquet")
    m = m[~m["is_annual"]]
    for col, desc in [("toll_under20_vehday_share", "收費期間未達20公里車輛日占比"),
                      ("toll_under20_vkt_share", "收費期間未達20公里延車公里占比"),
                      ("etag_share", "eTag 用戶車輛占收入比例"),
                      ("km_per_vehday", "每車輛日平均行駛公里")]:
        v = m[col]
        if col.endswith("share"):   # 短途占比會隨取消免費天數變動，先除以未取消天數比例再判斷
            v = v / m["free20_day_ratio"] if col.startswith("toll_under20_veh") else v
        med = v.median()
        mad = (v - med).abs().median()
        out = ((v - med).abs() > 5 * mad) & ((v - med).abs() > (0.10 if col.endswith("share") else 10))
        checks.append({"check": "Q8", "description": f"月別離群值：{desc}", "compared": int(v.notna().sum()),
                       "mismatched": int(out.sum()), "max_abs_diff": float((v - med).abs().max()),
                       "max_rel_diff": 0.0, "lhs": col, "rhs": "中位數±5MAD"})
        if out.any():
            mm = m.loc[out, ["year", "month", col]].rename(columns={col: "a"})
            mm.insert(0, "check", "Q8")
            mm["b"] = med
            mism.append(mm)

    qc = pd.DataFrame(checks)
    qc["result"] = np.where(qc["mismatched"] == 0, "通過", "有差異")
    # 已查明原因的差異（逐筆明細見 etc_qc_mismatches.csv）
    notes = {
        ("Q2a", "數值缺值"): "114年12月 030 表「eTag用戶繳費優惠車輛／其他車種」原始儲存格空白，視為缺值不補值",
        ("Q3", "252201042 12 個月月報加總 = 年報"): "僅小客／小貨／大客／大貨細類不符：103年1–9月、107年10、12月月報未分細類，"
                                               "年報卻有全年細類，月報加總偏低；車種大類與總計全數相符",
        ("Q8", "月別離群值：收費期間未達20公里車輛日占比"): "107年10月未達20公里車輛日 4,502 萬／4,587 萬（98.1%），"
                                               "同月延車公里占比 7.0% 正常，判定為原始報表車輛數異常；"
                                               "年度表另列剔除該月的 107 年占比",
        ("Q8", "月別離群值：每車輛日平均行駛公里"): "103年1–2月、104–105年2月、106年1月偏低，皆為春節暫停收費月份；"
                                          "依《報表簡要說明》暫停收費期間車輛數為交易數而非歸戶數，車輛日被高估，"
                                          "屬統計口徑而非錯誤；分析平均行駛距離時改用收費期間（071）口徑",
        ("Q3", "252201052 12 個月月報加總 = 年報"): "僅細類不符：103年1–9月月報未分小客／小貨／大客／大貨；大類與總計全數相符",
    }
    qc["note"] = [notes.get((c, d), "") if m > 0 else "" for c, d, m in zip(qc["check"], qc["description"], qc["mismatched"])]
    qc.to_csv(TAB / "etc_qc_checks.csv", index=False, encoding="utf-8-sig")
    if mism:
        pd.concat(mism, ignore_index=True).to_csv(TAB / "etc_qc_mismatches.csv", index=False, encoding="utf-8-sig")
    elif (TAB / "etc_qc_mismatches.csv").exists():
        (TAB / "etc_qc_mismatches.csv").unlink()
    pd.set_option("display.width", 250)
    print(qc[["check", "description", "compared", "mismatched", "result", "note"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
