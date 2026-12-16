"""A01 門架與路段的交流道名稱對照。

輸入
    data/raw/tdcs_meta/ETag.xml            高公局 TDCS 門架基本資料（motc20/ETag.xml）
    data/processed/tdcs/gantry.parquet     06 產出的門架清單
    data/processed/tdcs/m05a_1h/           06 產出，用來取得主線路段（起點門架→下游門架）
輸出
    data/processed/tdcs/gantry_interchange.parquet  門架 → 所在交流道區間
    outputs/tables/segment_interchange.csv          主線路段 → 交流道名稱（seg 與 B 的 08、09 相同）

下載基本資料（約 0.5 MB）：
    curl -o data/raw/tdcs_meta/ETag.xml https://tisvcloud.freeway.gov.tw/history/motc20/ETag.xml

用法：python -I scripts/A01_gantry_interchange.py
"""
from pathlib import Path
import xml.etree.ElementTree as ET

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
META = ROOT / "data" / "raw" / "tdcs_meta" / "ETag.xml"
TD = ROOT / "data" / "processed" / "tdcs"
TAB = ROOT / "outputs" / "tables"
NS = "{http://traffic.transportdata.tw/standard/traffic/schema/}"

# 分析期間（113 年）的門架在現行清單已改編號；依里程位置推定所在交流道區間
SUPPLEMENT = {
    "03F0394N": ("03F0385N", "113 年後改設為 03F0385N（38.5 km），依位置推定"),
    "03F0394S": ("03F0385S", "113 年後改設為 03F0385S（38.5 km），依位置推定"),
}


def read_etag(path):
    root = ET.parse(path).getroot()
    version = root.findtext(NS + "LinkVersion")
    rows = []
    for e in root.iter(NS + "ETag"):
        rows.append({
            "gantry_id": e.findtext(NS + "ETagGantryID"),
            "ic_from": e.findtext(f"{NS}RoadSection/{NS}Start"),
            "ic_to": e.findtext(f"{NS}RoadSection/{NS}End"),
            "lon": float(e.findtext(NS + "PositionLon")),
            "lat": float(e.findtext(NS + "PositionLat")),
        })
    return pd.DataFrame(rows), version


def gantry_table(etag, version):
    g = pd.read_parquet(TD / "gantry.parquet")
    out = g.merge(etag, on="gantry_id", how="left")
    out["ic_source"] = f"ETag.xml（版本 {version}）"
    out.loc[out["ic_from"].isna(), "ic_source"] = None
    e = etag.set_index("gantry_id")
    for gid, (sub, note) in SUPPLEMENT.items():
        m = out["gantry_id"] == gid
        if m.any() and out.loc[m, "ic_from"].isna().all():
            out.loc[m, ["ic_from", "ic_to", "lon", "lat"]] = e.loc[sub, ["ic_from", "ic_to", "lon", "lat"]].values
            out.loc[m, "ic_source"] = note
    return out


def seg_label_km(road, direction, a, b):
    lo, hi = sorted([a, b])
    return f"{road} {direction} {lo:.1f}–{hi:.1f} km"


def ic_label(f_from, f_to, t_from, t_to):
    """路段（上游門架 → 下游門架）的交流道名稱，依行車方向列出經過的交流道。

    兩門架在同一交流道區間：「甲–乙」；跨過一個交流道：「甲–乙–丙」（乙為路段中間的交流道）；
    其間交流道不只一個（罕見）：「甲–…–丁」。
    """
    if (f_from, f_to) == (t_from, t_to):
        return f"{f_from}–{f_to}"
    if f_to == t_from:
        return f"{f_from}–{f_to}–{t_to}"
    return f"{f_from}–…–{t_to}"


def segment_table(gi):
    s = pd.read_parquet(TD / "m05a_1h", columns=["gantry_from", "gantry_to", "is_mainline"])
    s = s[s["is_mainline"]].astype({"gantry_from": str, "gantry_to": str})
    s = s.drop_duplicates(["gantry_from", "gantry_to"])
    g = gi.set_index("gantry_id")
    s["seg"] = s["gantry_from"] + "→" + s["gantry_to"]
    s["road"] = s["gantry_from"].map(g["road"])
    s["direction"] = s["gantry_from"].map(g["direction"])
    s["km_from"] = s["gantry_from"].map(g["km"])
    s["km_to"] = s["gantry_to"].map(g["km"])
    s["label_km"] = [seg_label_km(*r) for r in s[["road", "direction", "km_from", "km_to"]].itertuples(index=False)]
    for end, col in (("from", "gantry_from"), ("to", "gantry_to")):
        s[f"{end}_ic_from"] = s[col].map(g["ic_from"])
        s[f"{end}_ic_to"] = s[col].map(g["ic_to"])
    s["ic_label"] = [ic_label(*r) for r in
                     s[["from_ic_from", "from_ic_to", "to_ic_from", "to_ic_to"]].itertuples(index=False)]
    s.loc[s[["from_ic_from", "to_ic_to"]].isna().any(axis=1), "ic_label"] = None
    s["label"] = s["label_km"] + "｜" + s["ic_label"]
    s["inferred"] = s["gantry_from"].isin(SUPPLEMENT) | s["gantry_to"].isin(SUPPLEMENT)
    cols = ["seg", "road", "direction", "km_from", "km_to", "label_km", "ic_label", "label",
            "gantry_from", "gantry_to", "from_ic_from", "from_ic_to", "to_ic_from", "to_ic_to", "inferred"]
    return s[cols].sort_values(["road", "direction", "km_from"]).reset_index(drop=True)


def main():
    etag, version = read_etag(META)
    gi = gantry_table(etag, version)
    gi.to_parquet(TD / "gantry_interchange.parquet", index=False)
    seg = segment_table(gi)
    seg.to_csv(TAB / "segment_interchange.csv", index=False, encoding="utf-8-sig")

    print(f"ETag.xml 版本 {version}：{len(etag)} 個門架")
    print(f"本研究門架 {len(gi)} 個；有交流道名稱 {gi['ic_from'].notna().sum()} 個"
          f"（依位置推定 {gi['ic_source'].str.contains('推定', na=False).sum()} 個）；"
          f"無名稱 {gi['ic_from'].isna().sum()} 個（{', '.join(gi.loc[gi['ic_from'].isna(), 'gantry_id'])}）")
    print(f"主線路段 {len(seg)} 段；有交流道名稱 {seg['ic_label'].notna().sum()} 段")
    print(seg[["seg", "label"]].head(5).to_string(index=False))


if __name__ == "__main__":
    main()
