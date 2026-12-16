# 程式說明

在專案根目錄依編號執行（Python 3.11 以上，套件見 `requirements.txt`）。每支程式的輸入輸出、時間，以及報告圖表與程式的對照，見 [`report/附錄_程式說明.md`](../report/附錄_程式說明.md)。

## A 資料工程（01–07）

電子收費報表與 TDCS 門架資料：

```
# 電子收費報表（約 30 秒）
python scripts/01_read_etc_reports.py     # 讀 1,716 張 xls → data/processed/etc_long_raw.parquet
python scripts/02_standardize_etc.py      # 清洗、標準化 → etc_tidy.parquet、etc_monthly.parquet
python scripts/03_quality_check_etc.py    # 27 項品質檢核 → outputs/tables/etc_qc_checks.csv
python scripts/04_eda_etc.py              # 趨勢圖表 → outputs/figures/A_fig1–6、outputs/tables/eda_*.csv

# D 日期表（需先跑 02；不到 1 秒）
python -I scripts/D01_calendar.py         # 假日與政策日期表 → data/raw/calendar.csv（核對不符即中止）

# TDCS 門架資料（下載約 160 MB；處理約 2 分鐘）
python -I scripts/05_download_tdcs.py     # 下載 M03A、M05A 2024-05-25～06-24 → data/raw/tdcs/
python -I scripts/06_clean_tdcs.py        # 清洗、分區 Parquet、每日檢核 → data/processed/tdcs/
python -I scripts/07_baseline_eda_tdcs.py # 基準表與圖 → data/processed/baseline.parquet、A_fig7–9

# 交流道名稱對照（需先跑 06；ETag.xml 已在 repo，約 3 秒）
python -I scripts/A01_gantry_interchange.py # → data/processed/tdcs/gantry_interchange.parquet、outputs/tables/segment_interchange.csv
```

## B 統計建模（08–09）

需先有上面產生的 `data/processed/`：

```
python -I scripts/08_bottleneck.py        # 瓶頸路段、分群、替代時段容量 → outputs/tables/B_*、B_fig1–4
python -I scripts/09_price_response.py    # 國3八折 DID／DDD、05:00 斷點、彈性表 → B_elasticity_results.csv、B_fig5–8
```

- 原始報表放在 `data/raw/etc_reports/{年}年/{年月}/`（資料夾「00」為全年）。
- TDCS 公開歷史檔最早為 2021-06-22。要下載其他期間或 M06A：
  `python -I scripts/05_download_tdcs.py --datasets M06A --start 2024-06-08 --end 2024-06-10`
  （06、07 目前只處理 M03A、M05A。）已下載的檔案會略過。
- 日別：有 D 的 `data/raw/calendar.csv`（欄位 日期、是否假日、連假名稱、連假第幾天）就用它，否則用 06 內建的端午連假日期。換日期表後重跑 06、07。
- `-I` 讓 Python 不從目前資料夾載入模組；處理下載檔時建議加上。
- 欄位定義見 `report/附錄_資料字典.md`。

## C 情境模擬（10–11）

```
python -I scripts/10_sim_inputs.py   # A、B 的輸出 → data/processed/sim/（約 5 秒；需先跑 08、09）
python -I scripts/11_simulation.py   # 方案 A／B／C 模擬 → outputs/tables/C_*.csv、outputs/figures/C_fig*.png（約 1 分鐘）
```

說明、如何接 B 的結果與第九章方法見 [`simlib/README.md`](simlib/README.md)。

## E 方案評估與試辦篩選（12）

```
python -I scripts/12_evaluation.py   # 讀 outputs/tables/B_*、C_* → outputs/tables/E_*.csv、outputs/figures/E_fig*.png（約 3 秒）
```

只讀取既有分析輸出表，不更動 `data/raw/` 與 `data/processed/`；若前置程式重跑更新表格，重新執行本檔即可更新第十章與簡報第 5 段所需表格與圖表。
