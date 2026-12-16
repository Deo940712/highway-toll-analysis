"""06 清洗 TDCS M03A／M05A，轉成依年月分區的 Parquet，並彙整 15 分鐘、1 小時時階

輸入：data/raw/tdcs/{M03A,M05A}/*.tar.gz（05 下載；直接串流讀取，不解壓到磁碟）
輸出：
    data/processed/tdcs/m03a_5min/year=YYYY/month=MM/m03a_YYYYMMDD.parquet
    data/processed/tdcs/m03a_15min/...、m03a_1h/...
    data/processed/tdcs/m05a_5min/...、m05a_15min/...、m05a_1h/...
    data/processed/tdcs/gantry.parquet           門架屬性（路線、方向、里程）
    data/processed/tdcs/calendar_used.parquet    本次使用的日別
    outputs/tables/tdcs_qc_daily.csv             每日品質檢核
    outputs/tables/tdcs_cleaning_log.csv         清洗規則與筆數
    outputs/tables/tdcs_anomaly_gantry_days.csv  白天長時間交通量為 0 的門架日（建立基準時剔除）

日別（平日／一般假日／連續假期）：若有 D 的 data/raw/calendar.csv 就用它，
否則用本檔內建的 113 年端午連假（2024-06-08～06-10）與週六日判斷。

用法：python -I scripts/06_clean_tdcs.py
"""
import io
import tarfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "tdcs"
OUT = ROOT / "data" / "processed" / "tdcs"
TAB = ROOT / "outputs" / "tables"

ROAD = {"01F": "國1", "01H": "國1高架", "03F": "國3", "03A": "國3甲", "05F": "國5"}
DIRN = {"S": "南下", "N": "北上", "E": "東向", "W": "西向"}
VTYPES = [31, 32, 41, 42, 5]

# D 的日期表尚未交付時使用；只涵蓋本次下載期間
BUILTIN_HOLIDAYS = {  # 日期: (連假名稱, 連假第幾天)
    "2024-06-08": ("端午節", 1),
    "2024-06-09": ("端午節", 2),
    "2024-06-10": ("端午節", 3),
}


def read_tar(path):
    """串流讀取 tar.gz 內所有 csv，回傳 (bytes, 檔案數)。不寫入磁碟。"""
    parts = []
    with tarfile.open(path, "r:gz") as t:
        for m in t.getmembers():
            if m.isfile() and m.name.endswith(".csv"):
                parts.append(t.extractfile(m).read())
    return b"".join(parts), len(parts)


def load_calendar(dates):
    cal_path = ROOT / "data" / "raw" / "calendar.csv"
    df = pd.DataFrame({"date": pd.to_datetime(sorted(dates))})
    df["weekday"] = df["date"].dt.dayofweek + 1  # 1=週一 … 7=週日
    if cal_path.exists():
        c = pd.read_csv(cal_path, encoding="utf-8-sig")
        c["date"] = pd.to_datetime(c["日期"])
        c = c.rename(columns={"連假名稱": "holiday_name", "連假第幾天": "holiday_day_n",
                              "是否假日": "is_holiday"})
        df = df.merge(c[["date", "is_holiday", "holiday_name", "holiday_day_n"]],
                      on="date", how="left")
        df["source"] = "calendar.csv"
        df["is_holiday"] = df["is_holiday"].astype(bool)  # csv 的 1/0 轉成布林；09 用 cal.loc[cal.is_holiday] 篩選
    else:
        key = df["date"].dt.strftime("%Y-%m-%d")
        df["holiday_name"] = key.map(lambda k: BUILTIN_HOLIDAYS.get(k, (None, None))[0])
        df["holiday_day_n"] = key.map(lambda k: BUILTIN_HOLIDAYS.get(k, (None, None))[1])
        df["is_holiday"] = df["holiday_name"].notna() | (df["weekday"] >= 6)
        df["source"] = "內建（待換 D 的 calendar.csv）"
    df["holiday_name"] = df["holiday_name"].where(df["holiday_name"].notna() & (df["holiday_name"] != ""))
    df["day_type"] = np.where(df["holiday_name"].notna(), "連續假期",
                              np.where(df["is_holiday"].astype(bool), "一般假日", "平日"))
    return df


def gantry_attrs(ids):
    g = pd.DataFrame({"gantry_id": sorted(set(ids))})
    g["road"] = g["gantry_id"].str[:3].map(ROAD)
    g["is_ramp"] = ~g["gantry_id"].str[3:7].str.isdigit()
    g["km"] = pd.to_numeric(g["gantry_id"].str[3:7], errors="coerce") / 10
    g["direction"] = g["gantry_id"].str[-1].map(DIRN)
    return g


def write_part(df, name, d):
    p = OUT / name / f"year={d.year}" / f"month={d.month:02d}"
    p.mkdir(parents=True, exist_ok=True)
    df.to_parquet(p / f"{name.split('_')[0]}_{d:%Y%m%d}.parquet", index=False)


def hmean_speed(df, keys):
    """空間平均速率的彙整：以交通量加權的調和平均 = Σ量 ÷ Σ(量/速率)。速率 0 或量 0 不計。"""
    ok = (df["speed_kmh"] > 0) & (df["volume"] > 0)
    x = df.assign(_v=df["volume"].where(ok, 0),
                  _t=(df["volume"] / df["speed_kmh"]).where(ok, 0))
    a = x.groupby(keys, observed=True).agg(volume=("volume", "sum"), _v=("_v", "sum"),
                                           _t=("_t", "sum")).reset_index()
    a["speed_kmh"] = (a["_v"] / a["_t"]).where(a["_t"] > 0)
    return a.drop(columns=["_v", "_t"])


def process_m03a(path, d):
    b, nfile = read_tar(path)
    df = pd.read_csv(io.BytesIO(b), header=None,
                     names=["ts", "gantry_id", "direction_code", "vehicle_type", "volume"])
    n0 = len(df)
    df["ts"] = pd.to_datetime(df["ts"], format="%Y-%m-%d %H:%M")
    qc = dict(dataset="M03A", date=d.date(), files=nfile, rows=n0,
              intervals=df["ts"].nunique(), gantries=df["gantry_id"].nunique(),
              null_volume=int(df["volume"].isna().sum()),
              negative_volume=int((df["volume"] < 0).sum()),
              off_date=int((df["ts"].dt.normalize() != d).sum()))
    df = df[df["ts"].dt.normalize() == d]
    dup = df.duplicated(["ts", "gantry_id", "vehicle_type"])
    qc["duplicates"] = int(dup.sum())
    df = df[~dup & df["volume"].notna() & (df["volume"] >= 0)].copy()
    qc["expected_rows"] = 288 * qc["gantries"] * len(VTYPES)
    qc["rows_kept"] = len(df)
    df["vehicle_type"] = df["vehicle_type"].astype("int16")
    df["volume"] = df["volume"].astype("int32")
    for c in ["gantry_id", "direction_code"]:
        df[c] = df[c].astype("category")
    write_part(df, "m03a_5min", d)
    for name, freq in [("m03a_15min", "15min"), ("m03a_1h", "1h")]:
        a = (df.assign(ts=df["ts"].dt.floor(freq))
             .groupby(["ts", "gantry_id", "direction_code", "vehicle_type"], observed=True)["volume"]
             .sum().reset_index())
        write_part(a, name, d)
    return qc, set(df["gantry_id"].astype(str))


def process_m05a(path, d):
    b, nfile = read_tar(path)
    df = pd.read_csv(io.BytesIO(b), header=None,
                     names=["ts", "gantry_from", "gantry_to", "vehicle_type", "speed_kmh", "volume"])
    n0 = len(df)
    df["ts"] = pd.to_datetime(df["ts"], format="%Y/%m/%d %H:%M")
    qc = dict(dataset="M05A", date=d.date(), files=nfile, rows=n0,
              intervals=df["ts"].nunique(),
              gantries=df[["gantry_from", "gantry_to"]].drop_duplicates().shape[0],
              null_volume=int(df["volume"].isna().sum()),
              negative_volume=int((df["volume"] < 0).sum()),
              off_date=int((df["ts"].dt.normalize() != d).sum()),
              speed_zero_with_volume=int(((df["speed_kmh"] == 0) & (df["volume"] > 0)).sum()),
              speed_over_160=int((df["speed_kmh"] > 160).sum()))
    df = df[df["ts"].dt.normalize() == d]
    dup = df.duplicated(["ts", "gantry_from", "gantry_to", "vehicle_type"])
    qc["duplicates"] = int(dup.sum())
    df = df[~dup & df["volume"].notna() & (df["volume"] >= 0)].copy()
    qc["expected_rows"] = 288 * qc["gantries"] * len(VTYPES)
    qc["rows_kept"] = len(df)
    # 量 > 0 但速率 0：視為速率缺值（保留交通量）
    df["speed_kmh"] = df["speed_kmh"].astype("float32").where(df["speed_kmh"] > 0)
    df["vehicle_type"] = df["vehicle_type"].astype("int16")
    df["volume"] = df["volume"].astype("int32")
    same_road = (df["gantry_from"].str[:3] == df["gantry_to"].str[:3]) & \
                (df["gantry_from"].str[-1] == df["gantry_to"].str[-1]) & \
                df["gantry_from"].str[3:7].str.isdigit() & df["gantry_to"].str[3:7].str.isdigit()
    df["is_mainline"] = same_road
    for c in ["gantry_from", "gantry_to"]:
        df[c] = df[c].astype("category")
    write_part(df, "m05a_5min", d)
    keys = ["ts", "gantry_from", "gantry_to", "is_mainline", "vehicle_type"]
    for name, freq in [("m05a_15min", "15min"), ("m05a_1h", "1h")]:
        a = hmean_speed(df.assign(ts=df["ts"].dt.floor(freq)), keys)
        a["speed_kmh"] = a["speed_kmh"].astype("float32")
        write_part(a, name, d)
    return qc, set(df["gantry_from"].astype(str)) | set(df["gantry_to"].astype(str))


def zero_run_anomalies():
    """白天（07–21 時）全車種交通量連續為 0 達 1 小時（12 個 5 分鐘）以上的門架日，
    判定為封閉或設備異常；5 分鐘資料保留，建立基準時剔除。"""
    d = pd.read_parquet(OUT / "m03a_5min", columns=["ts", "gantry_id", "volume"])
    t = d.groupby(["ts", "gantry_id"], observed=True)["volume"].sum().reset_index()
    t = t[(t["ts"].dt.hour >= 7) & (t["ts"].dt.hour < 21)].sort_values(["gantry_id", "ts"])
    t["date"] = t["ts"].dt.normalize()
    z = t["volume"].eq(0)
    new = (z != z.shift()) | (t["date"] != t["date"].shift()) | (t["gantry_id"] != t["gantry_id"].shift())
    grp = new.cumsum()  # 連續段不跨門架、不跨日
    t["run"] = z.groupby(grp).cumsum().where(z, 0)
    r = t.groupby(["gantry_id", "date"], observed=True).agg(
        max_zero_run_5min=("run", "max"), daytime_volume=("volume", "sum")).reset_index()
    r = r[r["max_zero_run_5min"] >= 12].copy()
    r["gantry_id"] = r["gantry_id"].astype(str)
    r["rule"] = "白天連續 1 小時以上交通量為 0"
    r.to_csv(TAB / "tdcs_anomaly_gantry_days.csv", index=False, encoding="utf-8-sig")
    return r


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    qcs, gids, dates = [], set(), set()
    for ds, fn in [("M03A", process_m03a), ("M05A", process_m05a)]:
        files = sorted((RAW / ds).glob(f"{ds}_*.tar.gz"))
        for f in files:
            d = pd.Timestamp(f.name[5:13])
            qc, g = fn(f, d)
            qcs.append(qc)
            gids |= g
            dates.add(d)
            print(ds, d.date(), qc["rows_kept"], "/", qc["rows"])

    q = pd.DataFrame(qcs)
    q["complete"] = (q["files"] == 288) & (q["intervals"] == 288) & (q["rows_kept"] == q["expected_rows"])
    q.to_csv(TAB / "tdcs_qc_daily.csv", index=False, encoding="utf-8-sig")

    g = gantry_attrs(gids)
    g.to_parquet(OUT / "gantry.parquet", index=False)
    cal = load_calendar(dates)
    cal.to_parquet(OUT / "calendar_used.parquet", index=False)

    log = []
    for ds in ["M03A", "M05A"]:
        x = q[q.dataset == ds]
        log.append(dict(dataset=ds, days=len(x), raw_rows=int(x["rows"].sum()),
                        removed_off_date=int(x["off_date"].sum()),
                        removed_duplicates=int(x["duplicates"].sum()),
                        removed_null_or_negative=int(x["null_volume"].sum() + x["negative_volume"].sum()),
                        rows_kept=int(x["rows_kept"].sum()),
                        speed_zero_with_volume_set_missing=int(x.get("speed_zero_with_volume", pd.Series([0])).fillna(0).sum()),
                        incomplete_days=int((~x["complete"]).sum())))
    an = zero_run_anomalies()
    log[0]["flagged_gantry_days_zero_run"] = len(an)
    pd.DataFrame(log).to_csv(TAB / "tdcs_cleaning_log.csv", index=False, encoding="utf-8-sig")
    print(pd.DataFrame(log).T)
    print(cal.groupby("day_type").size())


if __name__ == "__main__":
    main()
