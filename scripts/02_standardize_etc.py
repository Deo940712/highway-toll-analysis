"""步驟二：電子收費報表欄位標準化與整併。

輸入  data/processed/etc_long_raw.parquet（01 的輸出）
輸出  data/processed/etc_tidy.parquet          全部報表的標準化長表（資料字典見 report/附錄_資料字典.md）
      data/processed/etc_monthly.parquet       年月層級主要指標寬表（探索性分析與 B、C 直接使用）
      outputs/tables/etc_cleaning_log.csv      清洗規則與剔除筆數

清洗規則（編號對應 etc_cleaning_log.csv）
  R1 剔除非報表檔（110年/11012 的報送處理清單）
  R2 同資料夾同表號有重複檔時（例：1252201070_.xls），保留標準檔名；
     重複檔內容已與標準檔年度總計逐格比對一致
  R3 剔除重複的彙總頁（042/052 第 2 頁、071 第 4 頁等），以維度鍵去重，保留第一頁；值不同時記錄衝突
  R4 統一路段、方向、車種、繳費類別名稱；新舊表號、新舊格式合併為同一套欄位
  R5 070–072 的年月取自檔案所在資料夾；年報（資料夾 00）內的各月列另存 is_annual_detail=True 供核對
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
TAB = ROOT / "outputs" / "tables"

TABLE_INFO = {
    # 表號: (中文名稱, 指標, 期間類型, 單位)
    "252201030": ("高速公路計程收費之通行費收入", "通行費收入", "全部", "元"),
    "252201040": ("高速公路通過收費區位輛次", "通過收費區位輛次", "全部", "輛次"),
    "252201041": ("高速公路暫停收費期間通過收費區位輛次", "通過收費區位輛次", "暫停收費期間", "輛次"),
    "252201042": ("高速公路各收費路段之通行輛次─收費期間", "通過收費區位輛次", "收費期間", "輛次"),
    "252201050": ("高速公路通過收費區位延車公里", "延車公里", "全部", "車公里"),
    "252201051": ("高速公路暫停收費期間通過收費區位延車公里", "延車公里", "暫停收費期間", "車公里"),
    "252201052": ("高速公路各收費路段之延車公里─收費期間", "延車公里", "收費期間", "車公里"),
    "252201060": ("高速公路收費路段統計", None, "—", None),
    "252201070": ("高速公路延車公里與車輛數─以每車按日歸戶統計", None, "全部", None),
    "252201071": ("高速公路收費期間之延車公里與車輛數─以每車按日歸戶統計", None, "收費期間", None),
    "252201072": ("高速公路暫停收費期間之延車公里與車輛數─以每車按日歸戶統計", None, "暫停收費期間", None),
}

ROAD_MAP = {
    "總計": "全線", "國道1號": "國1", "國道1號高架": "國1高架", "國道3號": "國3",
    "國道3號甲": "國3甲", "國道5號": "國5",
}

# 車種：報表欄名 → (車種大類, 車種細類)；大類為 小型車/大型車/聯結車/其他/總計
def vehicle_from_parts(parts: list[str]) -> tuple[str, str]:
    p = [x for x in parts if x not in ("計", "合計")]
    if not p or p[0] == "總計":
        return "總計", "總計"
    major = p[0]
    minor = p[1] if len(p) > 1 else major
    return major, minor


PAY_MAP = {
    # 103–114/4 舊列名 → 標準名稱
    "eTag車輛": "eTag用戶車輛",
    "非eTag繳費用戶車輛": "非eTag繳費用戶車輛",
}
PAY_GROUP = {
    "eTag用戶車輛": "eTag", "eTag用戶繳費優惠車輛": "eTag", "eTag用戶欠費車輛": "eTag",
    "預約用戶車輛": "預約/VPS", "預約用戶繳費優惠車輛": "預約/VPS", "預約用戶欠費車輛": "預約/VPS",
    "VPS用戶車輛": "預約/VPS", "VPS用戶繳費優惠車輛": "預約/VPS", "VPS用戶欠費車輛": "預約/VPS",
    "非eTag繳費用戶車輛": "非eTag", "非eTag繳費用戶繳費優惠車輛": "非eTag", "非eTag繳費用戶欠費車輛": "非eTag",
    "其他": "其他", "總計": "總計",
}

MONTH_RE = re.compile(r"(?:民國)?(?:(\d{3})年)?\s*(?:(\d{1,2})月)?$")

log: list[dict] = []


def add_log(rule: str, desc: str, rows_before: int, rows_after: int, note: str = "") -> None:
    log.append({"rule": rule, "description": desc, "rows_before": rows_before,
                "rows_after": rows_after, "rows_removed": rows_before - rows_after, "note": note})


def parse_road_dir(row_label: str, row_parent: str) -> tuple[str, str]:
    if row_label in ("南下", "北上"):
        return ROAD_MAP.get(row_parent, row_parent), row_label
    return ROAD_MAP.get(row_label, row_label), "雙向"


def parse_060_label(label: str, parent: str) -> tuple[str, str, str]:
    """060 的列名如「國1 (基隆端─高雄端)」「南下 (基隆端→高雄端)」。回傳 (路段, 方向, 起訖)。"""
    m = re.match(r"^(\S+)\s*\((.+)\)$", label)
    if label == "總計":
        return "全線", "雙向", ""
    if not m:
        return label, "雙向", ""
    head, span = m.group(1), m.group(2)
    if head in ("南下", "北上"):
        proad = re.match(r"^(\S+)", parent).group(1) if parent else ""
        return proad, head, span
    return head, "雙向", span


def main() -> int:
    raw = pd.read_parquet(PROC / "etc_long_raw.parquet")
    n0 = len(raw)

    # R1：非報表檔在 01 已因無資料而未進入長表，這裡只記錄
    inv = pd.read_csv(TAB / "etc_file_inventory.csv")
    unknown = inv[inv["name_kind"] == "unknown"]["file"].tolist()
    add_log("R1", "剔除非報表檔（報送處理清單）", len(inv), len(inv) - len(unknown), "; ".join(unknown))

    # R2：重複檔
    std = raw[raw["name_kind"] != "old_variant"][["src_file", "table_id"]].drop_duplicates()
    std_keys = set(zip(std["src_file"].str.rsplit("/", n=1).str[0], std["table_id"]))
    raw["folder"] = raw["src_file"].str.rsplit("/", n=1).str[0]
    dup_variant = (raw["name_kind"] == "old_variant") & np.array(
        [(f, t) in std_keys for f, t in zip(raw["folder"], raw["table_id"])])
    dropped_files = sorted(raw.loc[dup_variant, "src_file"].unique())
    raw = raw[~dup_variant].copy()
    add_log("R2", "同資料夾同表號重複檔，保留標準檔名", n0, len(raw), "; ".join(dropped_files))

    info = raw["table_id"].map(TABLE_INFO)
    raw["table_name"] = info.str[0]
    raw["period_type"] = info.str[2]

    parts = raw["col_label"].str.split("|")
    out = []

    # --- 030 通行費收入 ---
    t = raw[raw["table_id"] == "252201030"].copy()
    t["measure"], t["unit"] = "通行費收入", "元"
    t["pay_type"] = t["row_label"].map(lambda s: PAY_MAP.get(s, s))
    t["pay_group"] = t["pay_type"].map(PAY_GROUP).fillna("其他")
    vp = t["col_label"].str.split("|").map(vehicle_from_parts)
    t["vehicle_major"], t["vehicle_minor"] = vp.str[0], vp.str[1]
    t["road"], t["direction"] = "全線", "雙向"
    out.append(t)

    # --- 040–052 輛次、延車公里 ---
    ids = ["252201040", "252201041", "252201042", "252201050", "252201051", "252201052"]
    t = raw[raw["table_id"].isin(ids)].copy()
    t["measure"] = t["table_id"].map(lambda x: TABLE_INFO[x][1])
    t["unit"] = t["table_id"].map(lambda x: TABLE_INFO[x][3])
    rd = [parse_road_dir(a, b) for a, b in zip(t["row_label"], t["row_parent"])]
    t["road"], t["direction"] = [r[0] for r in rd], [r[1] for r in rd]
    vp = t["col_label"].str.split("|").map(vehicle_from_parts)
    t["vehicle_major"], t["vehicle_minor"] = vp.str[0], vp.str[1]
    t["pay_type"] = t["pay_group"] = "總計"
    out.append(t)

    # --- 060 收費路段統計 ---
    t = raw[raw["table_id"] == "252201060"].copy()
    rd = [parse_060_label(a, b) for a, b in zip(t["row_label"], t["row_parent"])]
    t["road"], t["direction"], t["segment_span"] = [r[0] for r in rd], [r[1] for r in rd], [r[2] for r in rd]
    def m060(cl: str) -> tuple[str, str, str]:
        if cl.startswith("收費門架個數"):
            return "收費門架個數", "個", "總計"
        if cl.startswith("收費里程長度"):
            return "收費里程長度", "公里", "總計"
        if cl.startswith("公告牌價"):
            return "公告牌價", "元", cl.split("|")[-1]
        return cl, "", "總計"
    mm = t["col_label"].map(m060)
    t["measure"], t["unit"], t["vehicle_major"] = mm.str[0], mm.str[1], mm.str[2]
    t["vehicle_minor"] = t["vehicle_major"]
    t["pay_type"] = t["pay_group"] = "總計"
    out.append(t)

    # --- 070–072 按日歸戶 ---
    t = raw[raw["table_id"].isin(["252201070", "252201071", "252201072"])].copy()
    p = t["col_label"].str.split("|")
    head = p.str[0]
    t["measure"] = np.select([head.str.startswith("延車公里"), head.str.startswith("車輛數"), head.str.startswith("天數")],
                             ["延車公里", "車輛日數", "天數"], "其他")
    t["unit"] = t["measure"].map({"延車公里": "車公里", "車輛日數": "車輛日", "天數": "天"})
    def v07(pp: list[str]) -> tuple[str, str, str]:
        if pp[0].startswith("天數"):
            return "總計", "總計", pp[1]
        sub = "未達20公里" if pp[-1].startswith("未達最低") else "計"
        major, minor = vehicle_from_parts(pp[1:-1])
        return major, minor, sub
    vv = p.map(v07)
    t["vehicle_major"], t["vehicle_minor"], t["subset"] = vv.str[0], vv.str[1], vv.str[2]
    # 天數欄：subset 存天數類別
    t.loc[t["measure"] == "天數", "measure"] = t.loc[t["measure"] == "天數", "subset"].map(
        {"計程收費天數": "計程收費天數", "未取消20公里以下免費之天數收費標準": "未取消20公里免費天數"})
    t.loc[t["unit"] == "天", "subset"] = "計"
    # 年報內的各月列
    lab = t["row_label"].str.replace("民國", "", regex=False).str.replace(" ", "", regex=False)
    mo = lab.str.extract(r"(\d{1,2})月$")[0]
    t["detail_month"] = pd.to_numeric(mo, errors="coerce")
    t["is_annual_detail"] = (t["month"] == 0) & t["detail_month"].notna()
    # R6：月報（例：11302）同時列出「1 月至當月」各月與年累計列，只保留當月列；
    #     重複出現的前月列拿來和該月自己的月報比對，記錄是否有修正
    in_monthly = t["month"] > 0
    keep = ~in_monthly | (t["detail_month"] == t["month"])
    rep = t[~keep & t["detail_month"].notna()]
    cur = t[keep & in_monthly].groupby(["table_id", "year", "month", "col_label"])["value"].first()
    rv = rep.groupby(["table_id", "year", "detail_month", "src_file", "col_label"])["value"].first() \
        .droplevel("src_file")
    rv.index = rv.index.set_names(cur.index.names)
    j = pd.concat([rv.rename("repeated"), cur.reindex(rv.index).rename("own")], axis=1)
    n_rev = int((~np.isclose(j["repeated"], j["own"], rtol=1e-9, equal_nan=True)).sum())
    add_log("R6", "070–072 月報只保留當月列（剔除前月重複列與年累計列）", len(t), int(keep.sum()),
            f"前月重複列與該月月報不一致的格數：{n_rev} / {len(j)}")
    t = t[keep].copy()
    t["road"], t["direction"] = "全線", "雙向"
    t["pay_type"] = t["pay_group"] = "總計"
    out.append(t)

    tidy = pd.concat(out, ignore_index=True)
    tidy["subset"] = tidy["subset"].fillna("計")
    tidy["is_annual_detail"] = tidy["is_annual_detail"].fillna(False).astype(bool)
    tidy["segment_span"] = tidy["segment_span"].fillna("")
    # 年報內各月列：月份改為該月，並標記；年報總計列 month=0
    am = tidy["is_annual_detail"]
    tidy.loc[am, "month"] = tidy.loc[am, "detail_month"].astype(int)

    # R3：去重（重複彙總頁）
    key = ["table_id", "year", "month", "is_annual_detail", "road", "direction", "segment_span",
           "pay_type", "vehicle_major", "vehicle_minor", "measure", "subset"]
    before = len(tidy)
    tidy = tidy.sort_values(["sheet_no", "row_order"])
    grp = tidy.groupby(key, dropna=False)["value"]
    conflict = grp.transform(lambda s: s.nunique(dropna=True) > 1)
    n_conf = tidy.loc[conflict, key].drop_duplicates().shape[0]
    tidy = tidy.drop_duplicates(key, keep="first")
    add_log("R3", "重複彙總頁去重（以維度鍵保留第一頁）", before, len(tidy), f"數值衝突的鍵：{n_conf}")
    add_log("R4", "路段、方向、車種、繳費類別名稱標準化（不剔除）", len(tidy), len(tidy), "")
    add_log("R5", "年報內各月列標記 is_annual_detail（不剔除，供核對）", len(tidy), len(tidy),
            f"年報各月列 {int(tidy['is_annual_detail'].sum()):,} 筆")

    tidy["table_id_new"] = tidy["table_id"].map(
        {v: k for k, v in {"20623-01-%02d" % i: f"2522010{c}" for i, c in
                            enumerate(["30", "40", "41", "42", "50", "51", "52", "60", "70", "71", "72"], 1)}.items()})
    tidy["date"] = pd.to_datetime(dict(year=tidy["year"], month=tidy["month"].clip(lower=1), day=1))
    tidy.loc[tidy["month"] == 0, "date"] = pd.NaT
    cols = ["year", "roc_year", "month", "date", "is_annual_detail", "table_id", "table_id_new", "table_name",
            "measure", "period_type", "road", "direction", "segment_span", "pay_type", "pay_group",
            "vehicle_major", "vehicle_minor", "subset", "unit", "value", "src_file"]
    tidy = tidy[cols].sort_values(["table_id", "year", "month", "road", "direction"]).reset_index(drop=True)
    tidy.to_parquet(PROC / "etc_tidy.parquet", index=False)

    # ---- 年月指標寬表（只用月報；年報另以 month=0 保存）----
    mon = build_monthly(tidy[~tidy["is_annual_detail"]])
    mon.to_parquet(PROC / "etc_monthly.parquet", index=False)
    mon.to_csv(TAB / "etc_monthly.csv", index=False, encoding="utf-8-sig")

    pd.DataFrame(log).to_csv(TAB / "etc_cleaning_log.csv", index=False, encoding="utf-8-sig")
    print(pd.DataFrame(log)[["rule", "rows_before", "rows_after", "rows_removed", "note"]].to_string())
    print(f"etc_tidy：{len(tidy):,} 筆；etc_monthly：{len(mon)} 列")
    return 0


def pick(df: pd.DataFrame, **kw) -> pd.Series:
    m = pd.Series(True, index=df.index)
    for k, v in kw.items():
        m &= df[k] == v
    return df[m].set_index(["year", "month"])["value"]


def build_monthly(t: pd.DataFrame) -> pd.DataFrame:
    s = {}
    s["revenue"] = pick(t, table_id="252201030", pay_type="總計", vehicle_major="總計")
    s["revenue_etag"] = t[(t.table_id == "252201030") & (t.pay_group == "eTag") & (t.vehicle_major == "總計")] \
        .groupby(["year", "month"])["value"].sum()
    for vm in ["小型車", "大型車", "聯結車"]:
        s[f"revenue_{vm}"] = pick(t, table_id="252201030", pay_type="總計", vehicle_major=vm)
    s["passages"] = pick(t, table_id="252201040", road="全線", direction="雙向", vehicle_major="總計")
    s["vkt_050"] = pick(t, table_id="252201050", road="全線", direction="雙向", vehicle_major="總計")
    s["vkt"] = pick(t, table_id="252201070", measure="延車公里", vehicle_major="總計", subset="計")
    s["vkt_under20"] = pick(t, table_id="252201070", measure="延車公里", vehicle_major="總計", subset="未達20公里")
    s["vkt_suspended"] = pick(t, table_id="252201072", measure="延車公里", vehicle_major="總計", subset="計")
    s["vehicle_days"] = pick(t, table_id="252201070", measure="車輛日數", vehicle_major="總計", subset="計")
    s["vehicle_days_under20"] = pick(t, table_id="252201070", measure="車輛日數", vehicle_major="總計", subset="未達20公里")
    # 收費期間（071）口徑：期中報告表 5、表 6 的短途占比採此口徑
    s["vkt_toll"] = pick(t, table_id="252201071", measure="延車公里", vehicle_major="總計", subset="計")
    s["vkt_toll_under20"] = pick(t, table_id="252201071", measure="延車公里", vehicle_major="總計", subset="未達20公里")
    s["vehicle_days_toll"] = pick(t, table_id="252201071", measure="車輛日數", vehicle_major="總計", subset="計")
    s["vehicle_days_toll_under20"] = pick(t, table_id="252201071", measure="車輛日數", vehicle_major="總計", subset="未達20公里")
    s["toll_days"] = pick(t, table_id="252201070", measure="計程收費天數")
    s["free20_days"] = pick(t, table_id="252201070", measure="未取消20公里免費天數")
    m = pd.DataFrame(s).reset_index()
    # 103 年年報（資料夾 10300）的繳費類別只涵蓋新分類啟用後的 10–12 月，類別加總不等於總計；
    # 年度 eTag 收入一律改用 12 個月月報加總，避免口徑不一
    msum = m[m["month"] > 0].groupby("year")["revenue_etag"].sum()
    ann = m["month"] == 0
    m.loc[ann, "revenue_etag"] = m.loc[ann, "year"].map(msum).values
    m["etag_share"] = m["revenue_etag"] / m["revenue"]
    m["suspended_vkt_share"] = m["vkt_suspended"] / m["vkt"]
    m["free20_cancel_days"] = m["toll_days"] - m["free20_days"]
    m["under20_vehday_share"] = m["vehicle_days_under20"] / m["vehicle_days"]
    m["under20_vkt_share"] = m["vkt_under20"] / m["vkt"]
    m["toll_under20_vehday_share"] = m["vehicle_days_toll_under20"] / m["vehicle_days_toll"]
    m["toll_under20_vkt_share"] = m["vkt_toll_under20"] / m["vkt_toll"]
    m["free20_day_ratio"] = m["free20_days"] / m["toll_days"]
    m["km_per_vehday"] = m["vkt"] / m["vehicle_days"]
    m["revenue_per_vkt"] = m["revenue"] / m["vkt"]
    m["roc_year"] = m["year"] - 1911
    m["is_annual"] = m["month"] == 0
    return m.sort_values(["year", "month"]).reset_index(drop=True)


if __name__ == "__main__":
    sys.exit(main())
