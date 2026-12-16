"""C 情境模擬的參數設定。所有可調的假設都集中在這裡，報告第九章引用的設定值以此檔為準。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# ---- 資料位置 ---------------------------------------------------------------
PROCESSED = ROOT / "data" / "processed"
SIM_DIR = PROCESSED / "sim"                 # 10 產生的模擬輸入（可隨時重建）
TABLE_DIR = ROOT / "outputs" / "tables"
FIG_DIR = ROOT / "outputs" / "figures"
# B 的輸出（scripts/08_bottleneck.py、09_price_response.py）：10 讀這些表轉成 sim/bottlenecks_B、sim/elasticity_B
B_PROFILE = TABLE_DIR / "B_segment_profile.csv"         # 路段 × 日型 × 小時的壅塞重現率 rec
B_SHIFT = TABLE_DIR / "B_shift_capacity.csv"            # 瓶頸路段 × 日型的替代時段承接比例 room_share_of_peak
B_ELASTICITY_RESULTS = TABLE_DIR / "B_elasticity_results.csv"
B_ELASTICITY_ROW = "建議模擬值"                          # 彈性類型含此字的那一列（B 交接說明：模擬用這列）
B_REC_CUT = {"平日": 0.5, "一般假日": 0.5, "連續假期": 2 / 3}   # 與 08_bottleneck.py 的 REC_CUT 相同
# 手動覆寫（選用）：data/processed/B/ 放 bottlenecks、elasticity（csv 或 parquet）會優先使用
B_BOTTLENECKS = PROCESSED / "B" / "bottlenecks"   # 欄位見 scripts/simlib/README.md
B_ELASTICITY = PROCESSED / "B" / "elasticity"

# ---- 分析範圍 ---------------------------------------------------------------
ROADS = ["國1", "國3"]          # 期中報告研究範圍：國 1、國 3 主線（不含國 1 高架）
BASE_YEAR_ROC = 113             # 收入校正用的報表年度（與 TDCS 2024 期間同年）

# ---- 費率（元／公里）：以高公局現行公告核對後再定稿 ------------------------------
RATES = {31: 1.2, 32: 1.2, 41: 1.5, 42: 1.5, 5: 1.8}
VEHICLE_NAMES = {31: "小客車", 32: "小貨車", 41: "大客車", 42: "大貨車", 5: "聯結車"}
REPORT_VEHICLE = {"小客車": 31, "小貨車": 32, "大客車": 41, "大貨車": 42, "聯結車": 5}
FREE_KM = 20            # 每車每日免費里程
LONG_KM = 200           # 每車每日超過此里程打折
LONG_DISCOUNT = 0.75    # 超過 200 公里部分的費率倍數

# 路段收入 ＝ 流量 × 長度 × 牌價 × REVENUE_FACTOR；執行時由 10 的 calibration.json 覆寫
# （113 年實收 ÷ 牌價收入，反映 20 公里免費、長途折扣、eTag 優惠）
REVENUE_FACTOR = 1.0

# 小客車當量（換算容量用）：與 B 的 08_bottleneck.py 相同，全組一致
PCU = {31: 1.0, 32: 1.0, 41: 1.5, 42: 1.5, 5: 2.0}

# 一年中各日型的天數：由 D 的日期表（data/raw/calendar.csv）計算收入校正年度（113 年）的天數
# 113 年為平日 251、一般假日 100、連續假期 15（共 366 天）；找不到日期表時用此值
CALENDAR_YEAR = "2024"
_DAYS_FALLBACK = {"平日": 251, "一般假日": 100, "連續假期": 15}


def _days_per_year():
    import csv
    path = ROOT / "data" / "raw" / "calendar.csv"
    if not path.exists():
        return dict(_DAYS_FALLBACK)
    days = {k: 0 for k in _DAYS_FALLBACK}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["日期"].startswith(CALENDAR_YEAR) and r["日別"] in days:
                days[r["日別"]] += 1
    return days if sum(days.values()) >= 365 else dict(_DAYS_FALLBACK)


DAYS_PER_YEAR = _days_per_year()

# ---- 容量與自由車速（10 由 TDCS 估計）--------------------------------------------
CONGESTED_SPEED = 60    # 時速低於此值視為壅塞（與瓶頸門檻相同）
UNCONGESTED_CAP_UTIL = 0.80   # 31 天內從未壅塞的路段：容量 ＝ 觀測最大小時流量 ÷ 0.80
FREE_SPEED_PCTL = 0.90  # 自由車速 ＝ 路段小時車速的第 90 百分位

# ---- 暫定瓶頸表（B 交件前用；10 以 TDCS 逐日車速計算）------------------------------
PROVISIONAL_MIN_RECURRENCE = 0.5   # 同日型中至少一半的日子壅塞，才列為瓶頸時段

# ---- 彈性 ---------------------------------------------------------------------
# B 的彈性表還沒出來時，用這三組暫定值；B 交 elasticity 後自動改用下限／估計值／上限
# 依據：期中報告表 1，國 5 試辦加價 50%、尖峰交通量減 3.2% → 粗估彈性約 −0.06。
# 考慮 20 公里免費使實際漲幅小於 50%，上限放寬到 −0.3。
PROVISIONAL_ELASTICITIES = [-0.05, -0.1, -0.3]

# ---- 車流移轉 -------------------------------------------------------------------
SHIFT_SHARE = 0.5       # 因加價流失的車流中，有多少比例改到相鄰時段（其餘視為改道或取消）
SHIFT_WINDOW = 2        # 可移轉到前後幾個小時
TARGET_VC_MAX = 0.90    # 承接時段最多填到容量的 90%

# ---- 速率－流量（BPR）：程式會先用基準資料擬合，擬合失敗才用預設值 ----------------
BPR_ALPHA = 0.15
BPR_BETA = 4.0
FIT_BPR = True

# ---- 優先順序 ---------------------------------------------------------------------
WEIGHTS = {"recurrence": 0.4, "sensitivity": 0.3, "spare": 0.3}
WEIGHT_TESTS = {
    "預設 0.4/0.3/0.3": {"recurrence": 0.4, "sensitivity": 0.3, "spare": 0.3},
    "等權 1/3": {"recurrence": 1 / 3, "sensitivity": 1 / 3, "spare": 1 / 3},
    "重視壅塞 0.6/0.2/0.2": {"recurrence": 0.6, "sensitivity": 0.2, "spare": 0.2},
    "重視敏感度 0.2/0.6/0.2": {"recurrence": 0.2, "sensitivity": 0.6, "spare": 0.2},
    "重視承接 0.2/0.2/0.6": {"recurrence": 0.2, "sensitivity": 0.2, "spare": 0.6},
}

# ---- 方案設定 ---------------------------------------------------------------------
# 方案 A：優先順序前 N 個「路段 × 方向 × 日型 × 時段」尖峰加價
A_TOP_N = 20
A_PEAK_SURCHARGE = 0.50          # +50%（比照國 5 試辦加價 0.5 倍）

# 方案 B：有瓶頸的路段，離峰時段回饋；連假瓶頸時段另加價
B_OFFPEAK_DISCOUNT = -0.20       # −20%
B_OFFPEAK_VC = 0.50              # v/c 低於此值視為離峰
B_OFFPEAK_HOURS = range(6, 23)   # 只在 6–22 時給回饋（深夜不需要）
B_HOLIDAY_SURCHARGE = 0.30       # 連續假期瓶頸時段 +30%

# 方案 C：短途免費額度調整。20 公里門檻以「每車每日累計里程」為準（期中報告研究範圍）。
# 10 以報表 071（收費期間、按日歸戶）的車輛日數與延車公里，推估各車種每車每日里程分布：
#   未達 20 公里：截斷指數分布，平均值對齊報表；20 公里以上：20 ＋ 對數常態，平均值對齊報表。
# 之後若取得車輛識別資料，把實際分布寫成 data/processed/sim/vehicle_days.parquet 即可取代。
C_NEW_FREE_KM = 10               # 20 → 10 公里
C_OVER20_SIGMA = 1.0             # 20 公里以上部分的對數常態離散度（假設）
C_POINTS = 2000                  # 每個車種用幾個分位點代表分布
# 兩種版本都輸出：
#   方案C-增收：只縮減免費里程、費率不變 → 回答「調整免費額度可能增加的收入」（研究目的三）
#   方案C-中立：同時調降每公里費率，使收入與現行相同（以中間彈性情境求解）
C_VARIANTS = {"方案C-增收": False, "方案C-中立": True}
# 原本免費的車輛日無法算「價格變化率」，因此 C 以「廣義成本」（通行費＋時間成本）計算變化率
VOT = {31: 250, 32: 300, 41: 600, 42: 450, 5: 500}   # 時間價值（元／小時／車），假設值（見第九章研究限制）
TRIP_SPEED = 80                  # 換算旅行時間用（km/h）
DIST_BINS = [0, 10, 20, 50, 100, 200, 10_000]
DIST_LABELS = ["0–10", "10–20", "20–50", "50–100", "100–200", ">200"]
