# 以價制量：國道價格敏感度與差異化收費策略

期末報告的共用資料與程式庫：電子收費報表與 TDCS 門架資料的清洗（A）、瓶頸辨識與價格反應估計（B）、差異化收費情境模擬（C）、日期表（D）、方案評估與試辦流程（E），以及報告各章與簡報講稿。

全部程式的執行順序、輸入輸出，以及報告圖表由哪支程式產生，見 [`report/附錄_程式說明.md`](report/附錄_程式說明.md)。

> **組員第一次進來請先看 [`交接說明.md`](交接說明.md)**：內有各自要拿的檔案、讀取範例和使用注意事項。
> 分工與執行步驟見 `國道收費分析_期末報告分工與執行步驟.pdf`。

## 進度

| 組員 | 負責 | 狀態 |
|---|---|---|
| A 羅德銘 | 資料工程：讀取、下載、清洗、探索性分析；第四章、第六章、資料字典；簡報「資料」段 | ✅ 完成（含交流道名稱對照；M06A 不下載，理由見第四章 4.3.3） |
| B | 統計建模：瓶頸辨識（08）、價格反應估計（09）；第五、七、八章；簡報「方法與結果」段 | ✅ 初稿完成，見 [`B交接說明.md`](B交接說明.md) |
| C | 模擬與視覺化：調價優先順序與情境模擬（10、11）；第九章、第五章 5.5 節、附錄程式說明；簡報第 4 段 | ✅ 初稿完成（01–12 已重跑驗證），見 [`scripts/simlib/README.md`](scripts/simlib/README.md) |
| D | 文件整合、重跑驗證、日期表 `calendar.csv` | 進行中（已完成 `calendar.csv`） |
| E 尹俊程 | 實務與簡報：方案評估比較（12）；第十、十一章；簡報第 5 段與五段整合 | ✅ 初稿完成（含 18 張整合簡報），見 [`E交接說明.md`](E交接說明.md) |

## 資料內容

| 資料 | 期間 | 規模 | 清洗後檔案 |
|---|---|---|---|
| 高公局電子收費月報、年報（1,716 張 xls） | 民國 103–114 年 | 121,147 列 | `data/processed/etc_tidy.parquet`、`etc_monthly.parquet` |
| TDCS M03A 門架 5 分鐘流量 | 2024-05-25～06-24（31 天，含 113 年端午連假） | 1,513 萬筆 | `data/processed/tdcs/m03a_{5min,15min,1h}/` |
| TDCS M05A 路段 5 分鐘車速 | 同上 | 1,879 萬筆 | `data/processed/tdcs/m05a_{5min,15min,1h}/` |
| 路段 × 時段交通基準表 | 由上兩者彙整 | 339 個門架、195 萬列 | `data/processed/baseline.parquet` |
| 門架 → 交流道名稱對照 | TDCS 門架基本資料 ETag.xml（版本 25.12.1） | 339 個門架、327 個主線路段 | `data/processed/tdcs/gantry_interchange.parquet`、`outputs/tables/segment_interchange.csv` |

每個欄位的定義、單位和範例都在 [`report/附錄_資料字典.md`](report/附錄_資料字典.md)。

## 資料夾結構

```
├── 交接說明.md              ← 組員從這裡開始
├── requirements.txt
├── data/
│   ├── raw/etc_reports/     原始電子收費報表（依年／年月分資料夾）
│   ├── raw/calendar.csv     假日與政策日期表（D01 產生）
│   ├── raw/tdcs/            TDCS 原始壓縮檔（不在 repo，執行 05 下載）
│   ├── raw/tdcs_meta/       TDCS 門架基本資料 ETag.xml（交流道名稱來源）
│   └── processed/           清洗後的 Parquet，直接讀這裡（sim/ 為模擬輸入，不在 repo，執行 10 重建）
├── scripts/                 01–12、A01、D01 處理程式；simlib/ 為情境模擬模組；說明見 scripts/README.md
├── outputs/
│   ├── figures/             圖 A_fig1–9、B_fig1–8、C_fig1–8、E_fig1–2
│   └── tables/              檢核、清洗紀錄與各章結果表（A：etc_*／eda_*／tdcs_*；B_*；C_*；E_*）
├── report/                  摘要、第一～十一章、參考資料、附錄資料字典、附錄程式說明（Markdown）
└── slides/                  簡報第 1–5 段投影片與講稿、18 張整合簡報（.pptx）與產生腳本
```

## 快速開始

```
git clone https://github.com/Deo940712/highway-toll-analysis
cd highway-toll-analysis
pip install -r requirements.txt
```

只要讀資料，不必重跑程式：

```python
import pandas as pd
etc = pd.read_parquet("data/processed/etc_monthly.parquet")         # 年月收入、延車公里
base = pd.read_parquet("data/processed/baseline.parquet")           # 門架 × 日別 × 時段基準
spd = pd.read_parquet("data/processed/tdcs/m05a_15min")             # 逐日 15 分鐘路段車速
```

要從頭重跑（Python 3.11 以上；下載約 160 MB，其餘合計約 5 分鐘）：

```
python scripts/01_read_etc_reports.py
python scripts/02_standardize_etc.py
python scripts/03_quality_check_etc.py
python scripts/04_eda_etc.py
python -I scripts/D01_calendar.py
python -I scripts/05_download_tdcs.py
python -I scripts/06_clean_tdcs.py
python -I scripts/07_baseline_eda_tdcs.py
python -I scripts/A01_gantry_interchange.py
python -I scripts/08_bottleneck.py
python -I scripts/09_price_response.py
python -I scripts/10_sim_inputs.py
python -I scripts/11_simulation.py
python -I scripts/12_evaluation.py
```

## 資料清洗的主要結果（詳見第六章）

- 1,716 張報表全數讀入，27 項品質檢核中 22 項完全通過，其餘差異都已查明是原始報表本身的狀況。
- 重算結果與期中報告一致，並修正兩處：107 年短途占比剔除 10 月異常後為 35.6%，103 年 eTag 占比補為 93.7%。
- TDCS 31 天每日 288 個 5 分鐘檔全數齊全。端午連假的門架通過量比平日多 17.7%，壅塞從平日的都會早晚尖峰，轉為白天中段並擴及中南部。
- TDCS 公開歷史檔最早只到 2021-06-22，103 年國 5 試辦期間沒有門架資料。

## 協作方式

- 開始工作前先 `git pull`，避免覆蓋別人的修改。
- 各自的章節放在 `report/`、程式放在 `scripts/`，檔名加上章節或編號（例如 `report/第七章_瓶頸辨識.md`、`scripts/08_bottleneck.py`）。
- **不要直接改 `data/processed/` 和 `data/raw/`**。需要不同格式或期間的資料，請找 A 改程式後重新產生。
- 資料有問題或欄位看不懂，在 GitHub 開 issue 或在群組找 A。
