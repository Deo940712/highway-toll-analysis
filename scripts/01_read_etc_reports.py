"""步驟一：批次讀取高公局電子收費公務統計報表（103–114 年）。

讀取 data/raw/etc_reports/{年}/{年月}/*.xls，把每張報表（含「續」頁）攤平成長表格式：
一列 = 一個儲存格數值，附上報表代碼、年月、列標籤、欄標籤。
多層表頭依 xls 的合併儲存格資訊還原，所以新舊格式、欄位數不同的年份都能用同一套規則。

輸出
  data/processed/etc_long_raw.parquet   長表（尚未標準化路段、車種名稱）
  outputs/tables/etc_file_inventory.csv 每個檔案的讀取結果（檔名、表號、頁數、筆數、狀態）
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd
import xlrd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "etc_reports"
OUT = ROOT / "data" / "processed"
TAB = ROOT / "outputs" / "tables"

# 114 年 5 月起檔名改為 20623-01-xx，對照回舊表號（依《報表簡要說明》）
NEW_TO_OLD = {
    "20623-01-01": "252201030", "20623-01-02": "252201040", "20623-01-03": "252201041",
    "20623-01-04": "252201042", "20623-01-05": "252201050", "20623-01-06": "252201051",
    "20623-01-07": "252201052", "20623-01-08": "252201060", "20623-01-09": "252201070",
    "20623-01-10": "252201071", "20623-01-11": "252201072",
}
OLD_TO_NEW = {v: k for k, v in NEW_TO_OLD.items()}

STOP_PREFIX = ("填表", "資料來源", "附註", "備註", "說明")


def clean(s) -> str:
    """去除全形空白、換行與多餘空白。"""
    if s is None:
        return ""
    s = str(s).replace("\n", "").replace("\r", "")
    s = s.replace("　", " ")
    return re.sub(r"\s+", " ", s).strip()


def table_id_from_name(name: str) -> tuple[str | None, str]:
    """由檔名判斷舊表號；回傳 (表號, 檔名類型)。"""
    stem = Path(name).stem
    m = re.match(r"^(20623-01-\d{2})", stem)
    if m:
        return NEW_TO_OLD[m.group(1)], "new"
    m = re.match(r"^1?(2522010\d{2})(.*)$", stem)
    if m:
        suffix = m.group(2)
        return m.group(1), "old" if suffix == "" else "old_variant"
    return None, "unknown"


def header_grid(sh, merged, r0: int, r1: int) -> list[list[str]]:
    """取 r0..r1-1 列的表頭，合併儲存格的值填滿整個範圍。"""
    grid = [[clean(sh.cell_value(r, c)) for c in range(sh.ncols)] for r in range(r0, r1)]
    for rlo, rhi, clo, chi in merged:
        if rhi <= r0 or rlo >= r1:
            continue
        val = clean(sh.cell_value(rlo, clo))
        for r in range(max(rlo, r0), min(rhi, r1)):
            for c in range(clo, min(chi, sh.ncols)):
                grid[r - r0][c] = val
    return grid


def is_num(sh, r: int, c: int) -> bool:
    return sh.cell_type(r, c) == xlrd.XL_CELL_NUMBER


def parse_sheet(sh) -> tuple[str, str, list[dict]]:
    merged = sh.merged_cells
    title = clean(sh.cell_value(4, 0)) if sh.nrows > 4 else ""
    period = clean(sh.cell_value(5, 0)) if sh.nrows > 5 else ""

    # 表頭起點：第 5 列（0 起算）起第一個在第 1 欄以後有文字的列（070–072 沒有年月列，表頭從第 5 列開始）
    # 資料起點：第一個在第 1 欄以後出現數值的列
    hs = next((r for r in range(5, sh.nrows)
               if any(clean(sh.cell_value(r, c)) for c in range(1, sh.ncols))), None)
    if hs is None:
        return title, period, []
    ds = next((r for r in range(hs, sh.nrows)
               if any(is_num(sh, r, c) for c in range(1, sh.ncols))), None)
    if ds is None:
        return title, period, []

    grid = header_grid(sh, merged, hs, ds)
    row_header = grid[0][0].replace(" ", "") if grid else ""
    col_labels = {}
    for c in range(1, sh.ncols):
        parts = []
        for r in range(len(grid)):
            p = grid[r][c].replace(" ", "")
            if p and p not in parts:
                parts.append(p)
        if parts:
            col_labels[c] = "|".join(parts)

    records = []
    parent = ""
    order = 0
    for r in range(ds, sh.nrows):
        raw_label = str(sh.cell_value(r, 0))
        label = clean(raw_label)
        if label.startswith(STOP_PREFIX):
            break
        if not any(is_num(sh, r, c) for c in col_labels):
            continue
        indented = raw_label[:1] in ("　", " ")
        if not indented:
            parent = label
        order += 1
        for c, cl in col_labels.items():
            v = sh.cell_value(r, c)
            if is_num(sh, r, c):
                val = float(v)
            else:
                sv = clean(v)
                val = float("nan") if sv in ("", "-", "－", "…") else pd.to_numeric(sv.replace(",", ""), errors="coerce")
            records.append({
                "row_header": row_header, "row_order": order, "row_label": label,
                "row_parent": parent if indented else "", "col_label": cl, "value": val,
            })
    return title, period, records


def main() -> int:
    files = sorted(RAW.glob("*年/*/*.xls"))
    print(f"找到 {len(files)} 個 xls 檔")
    inv, frames = [], []
    for f in files:
        folder = f.parent.name                     # 例：10301、11400
        roc_year, month = int(folder[:3]), int(folder[3:])
        tid, kind = table_id_from_name(f.name)
        row = {"file": str(f.relative_to(RAW)).replace("\\", "/"), "roc_year": roc_year, "month": month,
               "table_id": tid, "name_kind": kind, "sheets": 0, "records": 0, "status": "ok", "title": ""}
        try:
            book = xlrd.open_workbook(str(f), formatting_info=True)
            recs_all = []
            titles = []
            for si in range(book.nsheets):
                title, period, recs = parse_sheet(book.sheet_by_index(si))
                titles.append(title)
                for rec in recs:
                    rec["sheet_no"] = si + 1
                    rec["sheet_title"] = title
                    rec["sheet_period"] = period
                recs_all.extend(recs)
            row["sheets"] = book.nsheets
            row["records"] = len(recs_all)
            row["title"] = titles[0] if titles else ""
            if recs_all:
                df = pd.DataFrame(recs_all)
                df["roc_year"], df["month"] = roc_year, month
                df["table_id"], df["name_kind"], df["src_file"] = tid, kind, row["file"]
                frames.append(df)
            else:
                row["status"] = "empty"
        except Exception as e:  # noqa: BLE001 — 記錄後繼續，不中斷整批
            row["status"] = f"error: {type(e).__name__}: {e}"
        inv.append(row)

    inv = pd.DataFrame(inv)
    TAB.mkdir(parents=True, exist_ok=True)
    inv.to_csv(TAB / "etc_file_inventory.csv", index=False, encoding="utf-8-sig")

    long = pd.concat(frames, ignore_index=True)
    long["table_id_new"] = long["table_id"].map(OLD_TO_NEW)
    long["year"] = long["roc_year"] + 1911
    cols = ["roc_year", "year", "month", "table_id", "table_id_new", "name_kind", "sheet_no",
            "sheet_title", "sheet_period", "row_header", "row_order", "row_label", "row_parent",
            "col_label", "value", "src_file"]
    long = long[cols]
    OUT.mkdir(parents=True, exist_ok=True)
    long.to_parquet(OUT / "etc_long_raw.parquet", index=False)

    print(inv["status"].value_counts().to_string())
    print(inv["name_kind"].value_counts().to_string())
    print(f"長表筆數：{len(long):,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
