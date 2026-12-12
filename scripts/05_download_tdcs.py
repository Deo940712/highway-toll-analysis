"""05 下載 TDCS 門架資料（M03A 交通量、M05A 路段速率）

來源：高公局交通資料庫歷史檔 https://tisvcloud.freeway.gov.tw/history/TDCS/
公開歷史檔最早為 2021-06-22（2026-12-12 確認）。

期間依分工規劃步驟一第 (2)(3) 段：一個國 1、國 3 連續假期前後各兩週，
並作為一般平日／假日的基準。選 113 年端午節連假（2024-06-08 六 ～ 06-10 一）：
    2024-05-25 ～ 2024-06-24，共 31 天

用法：
    python scripts/05_download_tdcs.py                # 預設 M03A、M05A，上述期間
    python scripts/05_download_tdcs.py --datasets M06A --start 2024-06-08 --end 2024-06-10
已下載且大小正確的檔案會略過，可重跑。只下載 .tar.gz，不解壓到磁碟（06 直接串流讀取）。
"""
import argparse
import csv
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "tdcs"
BASE = "https://tisvcloud.freeway.gov.tw/history/TDCS"
UA = {"User-Agent": "Mozilla/5.0 (course data download)"}

DEFAULT_START = date(2024, 5, 25)
DEFAULT_END = date(2024, 6, 24)


def daterange(a, b):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)


def remote_size(url):
    req = urllib.request.Request(url, method="HEAD", headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return int(r.headers.get("Content-Length", -1))


def download(url, dest, size):
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    got = tmp.stat().st_size
    if size > 0 and got != size:
        tmp.unlink()
        raise IOError(f"size mismatch {got} != {size}")
    tmp.replace(dest)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="+", default=["M03A", "M05A"])
    ap.add_argument("--start", type=date.fromisoformat, default=DEFAULT_START)
    ap.add_argument("--end", type=date.fromisoformat, default=DEFAULT_END)
    args = ap.parse_args()

    log_path = ROOT / "outputs" / "tables" / "tdcs_download_log.csv"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    old = {}
    if log_path.exists():
        with open(log_path, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                old[(row["dataset"], row["date"])] = row

    for ds in args.datasets:
        (RAW / ds).mkdir(parents=True, exist_ok=True)
        for d in daterange(args.start, args.end):
            ymd = d.strftime("%Y%m%d")
            name = f"{ds}_{ymd}.tar.gz"
            url = f"{BASE}/{ds}/{name}"
            dest = RAW / ds / name
            try:
                size = remote_size(url)
            except Exception as e:  # 404 等
                old[(ds, d.isoformat())] = dict(dataset=ds, date=d.isoformat(), file=name,
                                                bytes="", status=f"missing ({e})")
                print(ds, ymd, "missing", e)
                continue
            if dest.exists() and dest.stat().st_size == size:
                status = "exists"
            else:
                for attempt in range(3):
                    try:
                        download(url, dest, size)
                        status = "downloaded"
                        break
                    except Exception as e:
                        status = f"error ({e})"
                        time.sleep(3)
            old[(ds, d.isoformat())] = dict(dataset=ds, date=d.isoformat(), file=name,
                                            bytes=size, status=status)
            print(ds, ymd, status, size)

    rows = sorted(old.values(), key=lambda r: (r["dataset"], r["date"]))
    with open(log_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["dataset", "date", "file", "bytes", "status"])
        w.writeheader()
        w.writerows(rows)
    bad = [r for r in rows if r["status"] not in ("exists", "downloaded")]
    print(f"done: {len(rows)} files, {len(bad)} not ok -> {log_path}")


if __name__ == "__main__":
    main()
