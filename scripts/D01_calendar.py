"""
D01 假日與政策日期表（D 負責）

產出：
    data/raw/calendar.csv   每一天一列，供 scripts/06、07 判斷日別、B 的價格反應估計、
                            C 的全年天數（第九章 DAYS_PER_YEAR）使用

涵蓋期間（分工 PDF 步驟一：日期表須涵蓋分析期間每一天）：
    1. 2014-07-19～2014-10-19：103 年國 5 例假日差別收費試辦（8/16～9/21）前後各四週
    2. 2024-01-01～2024-12-31：113 年全年（含 A 的 TDCS 期間 2024-05-25～06-24；C 的全年天數）
    需要新期間時，在 PERIODS 加一段，並把該期間的假日、政策補進 HOLIDAYS／POLICIES。

欄位：
    日期                        西元 YYYY-MM-DD
    星期                        1=週一 … 7=週日（與 A 的 calendar_used.weekday 相同）
    是否假日                    1／0（週六日與國定假日為 1，補行上班日為 0）
    連假名稱                    3 天以上的國定假日連假才填；一般週末、單日國定假日留空（與 A 的定義一致）
    連假第幾天                  1、2、3…；非連假留空
    日別                        平日／一般假日／連續假期（與 06 的 day_type 判斷方式相同）
    暫停收費時段                當天的時鐘時段；跨午夜的措施拆到兩天，例如前一日 23 時至當日 6 時
    是否取消20公里免費          1／0
    是否單一費率                1／0
    國5試辦加減價方向與時段     只在 103 年國 5 試辦日填寫
    其他差別費率                例如國 3 新竹系統至燕巢系統再 8 折、清明前週休單一費率再 7 折
    備註                        單日國定假日名稱、補行上班等說明
    資料來源                    該列假日或政策的出處

未納入：颱風停班停課（各縣市不同，不屬於全國性放假）、五一勞動節（政府機關照常上班）。

檢核：
    1. 每段期間每一天都有一列、日期不重複、連假日一定是假日
    2. 與電子收費報表交叉核對每月「取消 20 公里免費」天數
       （outputs/tables/etc_monthly.csv，由 scripts/02 從 data/raw/etc_reports/ 產生）
    任一項不符即中止，不寫出檔案。

用法（在專案根目錄，先跑過 scripts/02）：
    python scripts/D01_calendar.py
"""
import csv
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "calendar.csv"

PERIODS = [
    (date(2014, 7, 19), date(2014, 10, 19)),   # 103 年國 5 試辦前後各四週
    (date(2024, 1, 1), date(2024, 12, 31)),    # 113 年全年
]


def days(first, last):
    d = first
    while d <= last:
        yield d
        d += timedelta(days=1)


# ================================================================ 假日
# 來源：行政院人事行政總處「政府行政機關辦公日曆表」
SRC_DGPA_103 = "人事行政總處103年政府行政機關辦公日曆表"
SRC_DGPA_113 = "人事行政總處113年政府行政機關辦公日曆表"

# 3 天以上連假：(名稱, 連假起日, 連假迄日, 來源)；起日可早於涵蓋期間，連假第幾天照實際計算
LONG_HOLIDAYS = [
    ("中秋節", date(2014, 9, 6), date(2014, 9, 8), SRC_DGPA_103),
    ("國慶日", date(2014, 10, 10), date(2014, 10, 12), SRC_DGPA_103),
    ("開國紀念日", date(2023, 12, 30), date(2024, 1, 1), SRC_DGPA_113),
    ("春節", date(2024, 2, 8), date(2024, 2, 14), SRC_DGPA_113),            # 2/8 除夕前一日調整放假
    ("兒童節及民族掃墓節", date(2024, 4, 4), date(2024, 4, 7), SRC_DGPA_113),
    ("端午節", date(2024, 6, 8), date(2024, 6, 10), SRC_DGPA_113),
]

# 不構成連假的平日國定假日：date -> (名稱, 來源)
SINGLE_HOLIDAYS = {
    date(2024, 2, 28): ("和平紀念日", SRC_DGPA_113),
    date(2024, 9, 17): ("中秋節", SRC_DGPA_113),
    date(2024, 10, 10): ("國慶日", SRC_DGPA_113),
}

# 補行上班日（週六上班，是否假日=0）：date -> (說明, 來源)
MAKEUP_WORKDAYS = {
    date(2024, 2, 17): ("補行上班（2/8 調整放假）", SRC_DGPA_113),
}

# ================================================================ 收費政策
# 每筆：起日、迄日、是否單一費率（同時取消 20 公里免費）、暫停收費型態、其他差別費率、來源
#   暫停收費型態：None；"0-5"＝每日 0 至 5 時；"23-6"＝每日前一日 23 時至當日 6 時
SEG_N3 = "國3新竹系統至燕巢系統 單一費率再8折"
POLICIES = [
    # 103 年
    (date(2014, 9, 6), date(2014, 9, 8), True, "23-6", SEG_N3, "高公局103年中秋連假疏導措施"),
    (date(2014, 10, 10), date(2014, 10, 12), True, "23-6", SEG_N3, "高公局103年國慶日連假疏導措施"),
    # 113 年（元旦連假 112/12/30～113/1/1，只有 1/1 在涵蓋期間）
    (date(2024, 1, 1), date(2024, 1, 1), True, "0-5", SEG_N3, "高公局113年元旦連假疏導措施"),
    (date(2024, 2, 8), date(2024, 2, 14), True, "0-5", SEG_N3, "高公局113年春節連假疏導措施"),
    (date(2024, 2, 28), date(2024, 2, 28), True, None, "", "高公局113年和平紀念日收費措施（單日假日單一費率）"),
    (date(2024, 3, 23), date(2024, 3, 24), True, None, "全線 單一費率再7折（清明前週休提前掃墓）", "高公局113年清明節連假疏導措施"),
    (date(2024, 3, 30), date(2024, 3, 31), True, None, "全線 單一費率再7折（清明前週休提前掃墓）", "高公局113年清明節連假疏導措施"),
    (date(2024, 4, 4), date(2024, 4, 7), True, "0-5", "", "高公局113年清明節連假疏導措施"),
    (date(2024, 6, 8), date(2024, 6, 10), True, "0-5", SEG_N3, "高公局113年端午連假疏導措施"),
    (date(2024, 9, 14), date(2024, 9, 15), True, None, "", "高公局113年中秋節收費措施"),
    (date(2024, 9, 17), date(2024, 9, 17), True, None, "", "高公局113年中秋節收費措施"),
    (date(2024, 10, 10), date(2024, 10, 10), True, None, "", "高公局113年國慶日收費措施（單日假日單一費率）"),
]

# 103 年國 5 例假日差別收費試辦（試辦期間仍有每日 20 公里免費）
#   來源：高公局「103年8月16日起…試辦4週『國5例假日差別收費措施』」、
#         高公局「國道5號試辦例假日差別收費說明資料（Q&A）」
SRC_N5 = "高公局103年國5例假日差別收費試辦"
N5_TRIAL = {}
for d in [date(2014, 8, 16), date(2014, 8, 23), date(2014, 9, 13), date(2014, 9, 20)]:
    N5_TRIAL[d] = "南下加價0.5倍 06:00-12:00"
for d in [date(2014, 8, 17), date(2014, 8, 24), date(2014, 9, 14), date(2014, 9, 21)]:
    N5_TRIAL[d] = "北上減價0.5倍 06:00-12:00"


def expand_policies():
    """展開成逐日：single_rate、toll_free 時段、其他差別費率、來源。"""
    single, other, free, src = {}, {}, {}, {}

    def add_src(d, s):
        src.setdefault(d, [])
        if s not in src[d]:
            src[d].append(s)

    for first, last, is_single, free_type, diff, s in POLICIES:
        for d in days(first, last):
            if is_single:
                single[d] = True
            if diff:
                other[d] = diff
            add_src(d, s)
            if free_type == "0-5":
                free.setdefault(d, []).append(("00:00", "05:00"))
            elif free_type == "23-6":
                free.setdefault(d - timedelta(days=1), []).append(("23:00", "24:00"))
                free.setdefault(d, []).append(("00:00", "06:00"))
                add_src(d - timedelta(days=1), s)
    return single, other, free, src


# ================================================================ 產生
COLUMNS = ["日期", "星期", "是否假日", "連假名稱", "連假第幾天", "日別",
           "暫停收費時段", "是否取消20公里免費", "是否單一費率",
           "國5試辦加減價方向與時段", "其他差別費率", "備註", "資料來源"]


def build_rows():
    long_map = {}
    for name, first, last, s in LONG_HOLIDAYS:
        for n, d in enumerate(days(first, last), start=1):
            long_map[d] = (name, n, s)
    single, other, free, pol_src = expand_policies()

    rows = []
    for first, last in PERIODS:
        for d in days(first, last):
            wd = d.isoweekday()
            srcs, notes = [], []
            name, nth = "", ""
            if d in long_map:
                name, nth, s = long_map[d]
                srcs.append(s)
            is_hol = 1 if (wd >= 6 or d in long_map or d in SINGLE_HOLIDAYS) else 0
            if d in SINGLE_HOLIDAYS:
                notes.append(SINGLE_HOLIDAYS[d][0])
                srcs.append(SINGLE_HOLIDAYS[d][1])
            if d in MAKEUP_WORKDAYS:
                is_hol = 0
                notes.append(MAKEUP_WORKDAYS[d][0])
                srcs.append(MAKEUP_WORKDAYS[d][1])
            day_type = "連續假期" if name else ("一般假日" if is_hol else "平日")

            is_single = 1 if single.get(d) else 0
            n5 = N5_TRIAL.get(d, "")
            srcs += pol_src.get(d, [])
            if n5:
                srcs.append(SRC_N5)

            rows.append({
                "日期": d.isoformat(),
                "星期": wd,
                "是否假日": is_hol,
                "連假名稱": name,
                "連假第幾天": nth,
                "日別": day_type,
                "暫停收費時段": ";".join(f"{a}-{b}" for a, b in sorted(free.get(d, []))),
                "是否取消20公里免費": is_single,   # 本表期間取消 20 公里免費的日子都是單一費率日
                "是否單一費率": is_single,
                "國5試辦加減價方向與時段": n5,
                "其他差別費率": other.get(d, ""),
                "備註": "；".join(notes),
                "資料來源": "；".join(dict.fromkeys(srcs)),
            })
    return rows


def check(rows):
    dates = [r["日期"] for r in rows]
    assert len(dates) == len(set(dates)), "日期重複（PERIODS 有重疊？）"
    for first, last in PERIODS:
        need = (last - first).days + 1
        got = sum(first.isoformat() <= x <= last.isoformat() for x in dates)
        assert got == need, f"{first}～{last} 應有 {need} 天，實際 {got} 天"
    for r in rows:
        assert r["是否假日"] in (0, 1)
        if r["連假名稱"]:
            assert r["是否假日"] == 1, f"{r['日期']} 是連假但不是假日"


def check_against_reports(rows):
    """與電子收費報表交叉核對：每月取消 20 公里免費的天數。

    報表來源：表 252201070（續）「計程收費天數」－「未取消20公里以下免費之天數」，
    由 A 的 scripts/02 從 data/raw/etc_reports/ 清洗後輸出於 outputs/tables/etc_monthly.csv
    （欄位 free20_cancel_days）。
    整月都在涵蓋期間內 → 天數必須相等；只涵蓋部分日子 → 日期表的天數不得超過報表。
    """
    path = ROOT / "outputs" / "tables" / "etc_monthly.csv"
    if not path.exists():
        print(f"[略過交叉核對] 找不到 {path.relative_to(ROOT)}，請先執行 scripts/02_standardize_etc.py")
        return
    report = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["month"] in ("", "0") or r["free20_cancel_days"] == "":
                continue
            report[(int(r["year"]), int(r["month"]))] = round(float(r["free20_cancel_days"]))

    covered, cancel = {}, {}
    for r in rows:
        ym = (int(r["日期"][:4]), int(r["日期"][5:7]))
        covered[ym] = covered.get(ym, 0) + 1
        cancel[ym] = cancel.get(ym, 0) + r["是否取消20公里免費"]

    print("與電子收費報表核對（每月取消 20 公里免費天數）：")
    errors = []
    for ym in sorted(covered):
        y, m = ym
        days_in_month = (date(y + (m == 12), m % 12 + 1, 1) - date(y, m, 1)).days
        full = covered[ym] == days_in_month
        rep = report.get(ym)
        if rep is None:
            print(f"  {y}-{m:02d}：報表無此月份，略過")
            continue
        ok = (cancel[ym] == rep) if full else (cancel[ym] <= rep)
        note = "整月" if full else f"部分月份 {covered[ym]}/{days_in_month} 天"
        print(f"  {y}-{m:02d}（{note}）：日期表 {cancel[ym]} 天，報表 {rep} 天  {'OK' if ok else '不一致'}")
        if not ok:
            errors.append(f"{y}-{m:02d}")
    assert not errors, f"取消 20 公里免費天數與報表不一致：{'、'.join(errors)}，請查證日期表"


def summary(rows):
    for first, last in PERIODS:
        sub = [r for r in rows if first.isoformat() <= r["日期"] <= last.isoformat()]
        cnt = {k: sum(r["日別"] == k for r in sub) for k in ["平日", "一般假日", "連續假期"]}
        print(f"  {first}～{last}：{len(sub)} 天，" + "、".join(f"{k} {v}" for k, v in cnt.items()))
    tdcs = [r for r in rows if "2024-05-25" <= r["日期"] <= "2024-06-24"]
    cnt = {k: sum(r["日別"] == k for r in tdcs) for k in ["平日", "一般假日", "連續假期"]}
    print("  TDCS 期間 2024-05-25～2024-06-24：" + "、".join(f"{k} {v}" for k, v in cnt.items()))


def main():
    rows = build_rows()
    check(rows)
    check_against_reports(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"已寫出 {OUT.relative_to(ROOT)}：{len(rows)} 天")
    summary(rows)


if __name__ == "__main__":
    main()
