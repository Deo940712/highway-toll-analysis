"""E 成果簡報產生程式：整合五位組員完整內容，產出 18 張 16:9 雜誌級 Editorial Design PowerPoint 簡報。

整合來源（全組五段皆已到齊）：
    - 第 1 段（D 施昱安）：slides/第1段_背景_投影片與講稿.md
    - 第 2 段（A 羅德銘）：slides/第2段_資料_投影片與講稿.md
    - 第 3 段（B 張涵翔）：slides/第3段_方法與結果_投影片與講稿.md
    - 第 4 段（C 蔡豐隆）：slides/第4段_模擬結果_投影片與講稿.md
    - 第 5 段（E 尹俊程）：slides/第5段_方案與結論_投影片與講稿.md
    - 全組姓名與分工：report/附錄_分工紀錄.md

輸出：
    slides/國道收費分析_期末成果簡報.pptx

執行方式（在專案根目錄）：
    python -I slides/build_slides.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "outputs" / "figures"
SLIDE_DIR = ROOT / "slides"
OUT_PPTX = SLIDE_DIR / "國道收費分析_期末成果簡報.pptx"

TOTAL_SLIDES = 18

# ---- 雜誌級 Editorial 色彩系統 -----------------------------------------------
C_INK_BG = RGBColor(0x13, 0x1B, 0x26)     # 深墨藍（封面與焦點分欄）
C_PAPER = RGBColor(0xF8, 0xF7, 0xF4)      # 溫潤紙白（內頁舒適底色）
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)      # 純白展板（無縫托襯 PNG 圖表）
C_INK = RGBColor(0x18, 0x1E, 0x26)        # 主文字深黑
C_SUB = RGBColor(0x50, 0x5A, 0x66)        # 次文字暖灰
C_MUTED = RGBColor(0x88, 0x91, 0x9C)      # 頁碼／註腳淺灰
C_RULE = RGBColor(0xDC, 0xDA, 0xD3)       # 紙白底專用暖灰細線
C_PLATE_EDGE = RGBColor(0xE4, 0xE2, 0xDC) # 圖表展板極細框線
C_PRIMARY = RGBColor(0x1C, 0x5A, 0xA6)    # 主色：國道深藍
C_ACCENT = RGBColor(0xD6, 0x5A, 0x28)     # 強調色：赤陶橘
C_ACCENT_SOFT = RGBColor(0xF0, 0x8A, 0x5D)# 深底用亮橘（高對比）
C_DARK_TEXT = RGBColor(0xF6, 0xF7, 0xF9)  # 深底反白字
C_DARK_SUB = RGBColor(0xB4, 0xBF, 0xCC)   # 深底次字
C_DARK_RULE = RGBColor(0x2D, 0x3B, 0x4E)  # 深底細線

FONT_MAIN = "Microsoft JhengHei"
SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
MX = 0.78
CW = 13.333 - 2 * MX  # 11.773 吋


def new_deck() -> Presentation:
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    return prs


def blank_slide(prs: Presentation, bg_color: RGBColor = C_PAPER):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = bg_color
    return slide


def set_notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text.strip()


def add_rect(slide, x: float, y: float, w: float, h: float, fill_color: RGBColor, border_color: RGBColor | None = None, border_pt: float = 0.75):
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.shadow.inherit = False
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill_color
    if border_color is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = border_color
        sh.line.width = Pt(border_pt)
    return sh


def add_line(slide, x1: float, y1: float, x2: float, y2: float, color: RGBColor = C_RULE, width_pt: float = 0.75):
    is_horiz = abs(y2 - y1) < 1e-4
    left = min(x1, x2)
    top = min(y1, y2)
    w = max(abs(x2 - x1), 0.005) if is_horiz else width_pt / 72.0
    h = width_pt / 72.0 if is_horiz else max(abs(y2 - y1), 0.005)
    return add_rect(slide, left, top, w, h, color)


def add_text(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    size: float = 16,
    bold: bool = False,
    color: RGBColor = C_INK,
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
    line_spacing: float = 1.25,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.0)
    for idx, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        r = p.add_run()
        r.text = line
        r.font.name = FONT_MAIN
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
    return tb


def add_points(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    items: list[tuple[str, str]],
    size: float = 16.5,
    space_after: float = 16,
    lead_color: RGBColor = C_INK,
    body_color: RGBColor = C_SUB,
    bullet_color: RGBColor = C_PRIMARY,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.0)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.32
        r0 = p.add_run()
        r0.text = "▪  "
        r0.font.name = FONT_MAIN
        r0.font.size = Pt(size - 2)
        r0.font.color.rgb = bullet_color
        if lead:
            r1 = p.add_run()
            r1.text = lead
            r1.font.name = FONT_MAIN
            r1.font.size = Pt(size)
            r1.font.bold = True
            r1.font.color.rgb = lead_color
        if body:
            r2 = p.add_run()
            r2.text = body
            r2.font.name = FONT_MAIN
            r2.font.size = Pt(size)
            r2.font.color.rgb = body_color
    return tb


def add_chart_plate(
    slide,
    filename: str,
    x: float,
    y: float,
    w: float,
    h: float,
    pad: float = 0.14,
    with_plate: bool = True,
):
    if with_plate:
        add_rect(slide, x, y, w, h, C_WHITE, border_color=C_PLATE_EDGE, border_pt=0.75)
    ix, iy, iw_box, ih_box = x + pad, y + pad, w - 2 * pad, h - 2 * pad
    path = FIG_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"找不到圖檔：{path}")
    with Image.open(path) as im:
        iw, ih = im.size
    ratio = iw / ih
    if ratio >= iw_box / ih_box:
        fw, fh = iw_box, iw_box / ratio
    else:
        fh, fw = ih_box, ih_box * ratio
    px = ix + (iw_box - fw) / 2
    py = iy + (ih_box - fh) / 2
    return slide.shapes.add_picture(str(path), Inches(px), Inches(py), Inches(fw), Inches(fh))


def set_cell_border(cell, top=None, bottom=None):
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("lnT", "lnB", "lnL", "lnR"):
        for old in tcPr.findall(qn(f"a:{tag}")):
            tcPr.remove(old)
        spec = top if tag == "lnT" else (bottom if tag == "lnB" else None)
        ln = OxmlElement(f"a:{tag}")
        if spec is None:
            ln.append(OxmlElement("a:noFill"))
        else:
            width_pt, hex_rgb = spec
            ln.set("w", str(int(width_pt * 12700)))
            sf = OxmlElement("a:solidFill")
            clr = OxmlElement("a:srgbClr")
            clr.set("val", hex_rgb)
            sf.append(clr)
            ln.append(sf)
        tcPr.append(ln)


def add_clean_table(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float],
    font_size: float = 15.5,
    highlight_rows: dict[int, RGBColor] | None = None,
    right_cols: set[int] | None = None,
):
    shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = shape.table
    tbl.first_row = False
    tbl.horz_banding = False
    tbl.vert_banding = False
    tblPr = tbl._tbl.tblPr
    for style_id in tblPr.findall(qn("a:tableStyleId")):
        tblPr.remove(style_id)
    total = sum(col_widths)
    for j, cw in enumerate(col_widths):
        tbl.columns[j].width = Inches(w * cw / total)

    right_cols = right_cols or set()
    highlight_rows = highlight_rows or {}

    for j, htext in enumerate(headers):
        cell = tbl.cell(0, j)
        cell.fill.background()
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.08)
        cell.margin_right = Inches(0.10)
        cell.margin_top = Inches(0.06)
        cell.margin_bottom = Inches(0.08)
        set_cell_border(cell, top=(1.6, "181E26"), bottom=(1.0, "181E26"))
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT if j in right_cols else PP_ALIGN.LEFT
        r = p.add_run()
        r.text = htext
        r.font.name = FONT_MAIN
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = C_INK

    for i, rvals in enumerate(rows):
        is_last = i == len(rows) - 1
        rcol = highlight_rows.get(i)
        for j, val in enumerate(rvals):
            cell = tbl.cell(i + 1, j)
            cell.fill.background()
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.10)
            cell.margin_top = Inches(0.08)
            cell.margin_bottom = Inches(0.08)
            set_cell_border(cell, bottom=(1.6, "181E26") if is_last else (0.6, "DCDAD3"))
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT if j in right_cols else PP_ALIGN.LEFT
            r = p.add_run()
            r.text = val
            r.font.name = FONT_MAIN
            r.font.size = Pt(font_size)
            r.font.bold = (j == 0) or (rcol is not None)
            r.font.color.rgb = rcol if rcol else (C_INK if j == 0 else C_SUB)
    return shape


def add_header(slide, tag: str, title: str, page_num: int):
    add_line(slide, MX, 0.44, MX + 0.36, 0.44, color=C_ACCENT, width_pt=2.5)
    add_text(slide, MX + 0.48, 0.33, 9.5, 0.28, tag, size=11.5, bold=True, color=C_PRIMARY)
    add_text(slide, MX, 0.66, CW, 0.56, title, size=25.5, bold=True, color=C_INK, line_spacing=1.12)
    add_line(slide, MX, 1.32, 13.333 - MX, 1.32, color=C_RULE, width_pt=0.8)

    add_footer(slide, page_num)


def add_footer(slide, page_num: int, dark_left: bool = False):
    """極簡頁腳：只保留右下角頁碼，移除每頁重複的專案標題噪音。"""
    add_text(
        slide,
        13.333 - MX - 1.2,
        7.08,
        1.2,
        0.26,
        f"{page_num:02d} / {TOTAL_SLIDES:02d}",
        size=10.5,
        bold=True,
        color=C_SUB,
        align=PP_ALIGN.RIGHT,
    )


def add_stat(slide, x: float, y: float, w: float, val: str, label: str, sub: str = "", val_color: RGBColor = C_INK, val_size: float = 44):
    vh = max(0.76, val_size * 1.25 / 72.0)
    add_text(slide, x, y, w, vh, val, size=val_size, bold=True, color=val_color, line_spacing=1.0)
    add_text(slide, x, y + vh + 0.04, w, 0.36, label, size=16, bold=True, color=C_INK)
    if sub:
        add_text(slide, x, y + vh + 0.42, w, 0.54, sub, size=13.5, color=C_SUB, line_spacing=1.25)


def add_dark_banner(slide, y: float, label: str, message: str, accent: RGBColor = C_ACCENT_SOFT):
    add_rect(slide, MX, y, CW, 0.66, C_INK_BG)
    add_rect(slide, MX, y, 0.10, 0.66, accent)
    tb = slide.shapes.add_textbox(Inches(MX + 0.32), Inches(y + 0.05), Inches(CW - 0.50), Inches(0.56))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.0)
    p = tf.paragraphs[0]
    r1 = p.add_run()
    r1.text = f"{label}　"
    r1.font.name = FONT_MAIN
    r1.font.size = Pt(15.5)
    r1.font.bold = True
    r1.font.color.rgb = accent
    r2 = p.add_run()
    r2.text = message
    r2.font.name = FONT_MAIN
    r2.font.size = Pt(15.5)
    r2.font.bold = True
    r2.font.color.rgb = C_DARK_TEXT


# =============================================================================
# 18 張雜誌級 Editorial Design 投影片（五位組員完整整合版）
# =============================================================================

def build_all_slides() -> Path:
    prs = new_deck()

    # -------------------------------------------------------------------------
    # 01 封面（D 施昱安：依 slides/第1段_背景_投影片與講稿.md）
    # -------------------------------------------------------------------------
    s = blank_slide(prs, C_INK_BG)
    add_rect(s, 0.0, 0.0, 0.18, 7.5, C_ACCENT)
    add_text(s, MX + 0.15, 1.38, 8.5, 0.38, "巨量資料分析　期末報告｜第 5 組", size=14.5, bold=True, color=C_ACCENT_SOFT)
    add_text(
        s,
        MX + 0.15,
        1.98,
        11.2,
        2.05,
        "以價制量：\n國道價格敏感度與差異化收費策略",
        size=44,
        bold=True,
        color=C_DARK_TEXT,
        line_spacing=1.22,
    )
    add_text(
        s,
        MX + 0.15,
        4.26,
        10.4,
        0.72,
        "結合電子收費統計與門架交通大數據",
        size=20,
        color=C_DARK_SUB,
        line_spacing=1.35,
    )
    add_line(s, MX + 0.15, 5.62, 13.333 - MX, 5.62, color=C_DARK_RULE, width_pt=0.8)
    add_text(
        s,
        MX + 0.15,
        5.88,
        8.6,
        0.80,
        "組員：羅德銘、張涵翔、蔡豐隆、施昱安、尹俊程",
        size=14.0,
        color=C_DARK_SUB,
    )
    add_text(s, 13.333 - MX - 2.6, 5.88, 2.6, 0.40, "115 年 12 月 18 日", size=14.0, color=C_DARK_SUB, align=PP_ALIGN.RIGHT)
    set_notes(
        s,
        "【第 1 段｜報告人：D 施昱安｜1-1 封面（約 15 秒）】\n"
        "大家好，我們這組的題目是「以價制量」，想用國道的收費資料和門架交通資料，回答一個問題：國道能不能用價格，把尖峰的車流移開。",
    )

    # -------------------------------------------------------------------------
    # 02 簡報目錄（極致簡約：左欄純粹留白＋右欄大字五篇章，無多餘副標小字）
    # -------------------------------------------------------------------------
    s = blank_slide(prs, C_PAPER)
    add_rect(s, 0.0, 0.0, 4.35, 7.5, C_INK_BG)
    add_line(s, MX, 2.55, MX + 0.65, 2.55, color=C_ACCENT_SOFT, width_pt=3.0)
    add_text(s, MX, 2.80, 3.0, 0.35, "CONTENTS", size=12.5, bold=True, color=C_ACCENT_SOFT)
    add_text(s, MX, 3.24, 3.2, 0.90, "簡報目錄", size=40, bold=True, color=C_DARK_TEXT)
    add_footer(s, 2, dark_left=True)

    toc = [
        ("01", "研究背景與問題定義", C_PRIMARY),
        ("02", "資料來源與清洗檢核", C_PRIMARY),
        ("03", "瓶頸辨識與價格反應", C_PRIMARY),
        ("04", "差異化費率情境模擬", C_PRIMARY),
        ("05", "方案評估、試辦與結論", C_ACCENT),
    ]
    rx = 5.05
    rw_toc = 13.333 - MX - rx - 0.95
    for i, (num, title_t, col) in enumerate(toc):
        ty = 1.22 + i * 1.08
        add_text(s, rx, ty, 0.80, 0.56, num, size=28, bold=True, color=col)
        add_text(s, rx + 0.95, ty + 0.05, rw_toc, 0.48, title_t, size=22.0, bold=True, color=C_INK)
        if i < 4:
            add_line(s, rx, ty + 0.82, 13.333 - MX, ty + 0.82, color=C_RULE, width_pt=0.7)
    set_notes(
        s,
        "【第 1 段｜報告人：D 施昱安｜目錄（約 10 秒）】\n"
        "報告分成五個段落，由五位組員各自報告負責的內容：我先介紹背景與問題，接著羅德銘講資料、張涵翔講瓶頸與價格敏感度、蔡豐隆講三套方案模擬，最後尹俊程講方案篩選、法規與試辦建議。",
    )

    # -------------------------------------------------------------------------
    # 03 研究背景
    s = blank_slide(prs)
    add_header(s, "01｜研究背景", "塞在特定路段與時段，但收費幾乎全線一致", 3)

    # 左欄：兩種壅塞（寬 4.05 吋）
    add_text(s, MX, 1.56, 4.0, 0.38, "兩種截然不同的塞車", size=18, bold=True, color=C_PRIMARY)
    add_line(s, MX, 2.02, MX + 3.85, 2.02, color=C_PRIMARY, width_pt=2.0)
    add_stat(s, MX, 2.22, 3.9, "天天發生", "平日都會上下班尖峰", "集中在都會區主線通勤時段", C_INK, 30)
    add_line(s, MX, 3.86, MX + 3.85, 3.86, color=C_RULE, width_pt=0.7)
    add_stat(s, MX, 4.08, 3.9, "1.4 倍", "假日與連假瓶頸路段", "113 年端午首日南下車流為平日 1.4 倍", C_ACCENT, 36)

    # 右欄：現行三項價格工具三線表（寬 7.25 吋）
    rx = 5.25
    rw = 13.333 - MX - rx
    add_text(s, rx, 1.56, rw, 0.38, "現行價格工具大多全線齊一，效果有限", size=18, bold=True, color=C_INK)
    add_clean_table(
        s,
        rx,
        2.06,
        rw,
        3.55,
        ["現行價格工具", "實施範圍", "目前看到的效果"],
        [
            ["每日 20 公里免費", "全線、每天", "短途車輛日占 1/3\n里程只占約 6%"],
            ["連假單一費率\n夜間暫停收費", "全線、整天或\n固定時段", "113 年暫停收費僅占\n全年延車公里 0.4%"],
            ["103 年國 5 尖峰\n加價 50% 試辦", "單一路線\n週末上午", "加價時段交通量\n僅減少 3.2%"],
        ],
        col_widths=[2.35, 1.95, 2.95],
        font_size=13.5,
        highlight_rows={2: C_ACCENT},
    )

    add_dark_banner(
        s,
        6.02,
        "財務現況",
        "國道基金營運資金 108 年底起多為負值 → 調價不能只看交通，也必須顧到收入",
    )
    set_notes(
        s,
        "【第 1 段｜報告人：D 施昱安｜1-2 研究背景（約 50 秒）】\n"
        "國道的壅塞有兩種：一種是平日都會區的上下班尖峰，幾乎天天發生；另一種是假日和連假的瓶頸路段，像 113 年端午連假第一天，往南的車量大約是平日的一點四倍。可是現在的價格工具，像每天 20 公里免費、連假單一費率、半夜免收費，大多是整條路線一起實施，不分路段也不分時段。103 年國 5 試過週末尖峰加價五成，加價時段的車流只少了 3.2%。再加上國道基金的營運資金這幾年多半是負的，所以調價不能只看交通，也要看收入。",
    )

    # -------------------------------------------------------------------------
    # 04 問題定義（砍掉重複導言，讓四大子問題居中舒展）
    s = blank_slide(prs)
    add_header(s, "01｜問題定義", "核心問題：能不能用價格對準瓶頸，同時兼顧公平與收入？", 4)

    qs = [
        ("01", "瓶頸與空間", "哪些路段、時段一直塞？前後還有空位嗎？", "壅塞辨識與容量分析", C_PRIMARY),
        ("02", "價格敏感度", "用路人對通行費的漲價或打折有多敏感？", "準實驗彈性估計", C_PRIMARY),
        ("03", "三方案模擬", "尖峰加價、離峰回饋、短途免費調整怎麼影響車流與收入？", "差異化費率情境模擬", C_PRIMARY),
        ("04", "試辦與退場", "哪個方案能先試辦？怎麼監測與退場？", "法規檢核與閉環試辦", C_ACCENT),
    ]
    cw4 = (CW - 0.9) / 4
    for i, (num, head, desc, sub_tag, col) in enumerate(qs):
        cx = MX + i * (cw4 + 0.30)
        add_text(s, cx, 1.88, cw4, 0.72, num, size=44, bold=True, color=col)
        add_line(s, cx, 2.72, cx + cw4, 2.72, color=col, width_pt=2.8)
        add_text(s, cx, 2.96, cw4, 0.42, head, size=18.5, bold=True, color=C_INK)
        add_text(s, cx, 3.48, cw4, 1.35, desc, size=15.0, color=C_SUB, line_spacing=1.45)
        add_text(s, cx, 4.96, cw4, 0.36, sub_tag, size=13.0, bold=True, color=col)

    add_dark_banner(s, 5.88, "評估底線", "所有差異化收費方案皆須守住「通行費收入不低於現況」")
    set_notes(
        s,
        "【第 1 段｜報告人：D 施昱安｜1-3 問題定義（約 55 秒）】\n"
        "所以我們的問題是：能不能用門架的大數據，估出不同路段、時段、車種對價格的敏感度，再設計出對準瓶頸的收費方式，同時兼顧公平和國道基金的收入。我們把它拆成四個小問題：第一，哪裡、什麼時候會一直塞，前後時段有沒有空間；第二，用路人對價格到底多敏感；第三，如果尖峰加價、離峰回饋，或調整 20 公里免費，車流、收入和不同用路人會怎麼變；第四，哪個方案值得試辦，又要怎麼監測和退場。所有方案都有一個底線：收入不能比現在少。接下來先請德銘說明我們用了哪些資料。（轉場給 A）",
    )

    # -------------------------------------------------------------------------
    # 第 2 段（A 羅德銘）：05–07
    # -------------------------------------------------------------------------

    # 05 資料來源
    s = blank_slide(prs)
    add_header(s, "02｜資料來源", "整合三類官方資料：12 年報表 ＋ 3,393 萬筆門架車流", 5)
    add_stat(s, MX, 1.62, 3.6, "1,716 張", "電子收費統計報表", "民國 103–114 年（12 年）", C_PRIMARY, 44)
    add_stat(s, MX + 4.1, 1.62, 3.9, "3,393 萬", "TDCS 門架交通筆數", "339 座門架、每 5 分鐘紀錄", C_INK, 44)
    add_stat(s, MX + 8.3, 1.62, 3.4, "31 天", "113 年端午連假前後", "每日 288 時段全數齊全", C_ACCENT, 44)

    add_clean_table(
        s,
        MX,
        3.82,
        CW,
        2.68,
        ["資料類別", "資料粒度", "幫我們回答什麼？"],
        [
            ["高公局電子收費報表", "11 種月報與年報", "12 年收入成長、車種與路線占比"],
            ["TDCS M03A／M05A", "每 5 分鐘流量與車速", "建立路段基準，辨識瓶頸與彈性"],
            ["假日與政策日期表", "逐日標記連假與費率", "區分平日／假日／連假與價變日"],
        ],
        col_widths=[3.4, 3.4, 4.9],
        font_size=16,
    )
    set_notes(
        s,
        "【第 2 段｜報告人：A 羅德銘｜2-1 資料來源與資料量（約 40 秒）】\n"
        "我們的資料有三類。第一類是高公局 12 年的電子收費統計報表，一共 1,716 張 Excel；第二類是 TDCS 門架資料，可以看到每 5 分鐘、每個門架的車流和車速，我們抓了 113 年端午連假前後各兩週，一共 31 天、3,393 萬筆；第三類是我們自己整理的假日與政策日期表，用來區分平日、假日和連假。",
    )

    # 06 資料清洗與檢核
    s = blank_slide(prs)
    add_header(s, "02｜清洗與品質把關", "自動化清洗與 27 項核對，順手抓出原始報表異常", 6)

    add_text(s, MX, 1.82, 2.5, 0.45, "電子收費報表", size=18.5, bold=True, color=C_PRIMARY)
    add_text(
        s,
        MX + 2.75,
        1.82,
        8.95,
        0.95,
        "1,716 張 Excel  →  自動還原合併表頭與去重  →  12.1 萬筆 Parquet\n27 項自動檢核：22 項全通過，其餘 5 項差異都查明來自原始報表",
        size=16.5,
        color=C_INK,
        line_spacing=1.5,
    )
    add_line(s, MX, 3.22, 13.333 - MX, 3.22, color=C_RULE, width_pt=0.8)

    add_text(s, MX, 3.58, 2.5, 0.45, "TDCS 門架資料", size=18.5, bold=True, color=C_INK)
    add_text(
        s,
        MX + 2.75,
        3.58,
        8.95,
        0.95,
        "62 個每日壓縮檔串流讀取  →  31 天全齊全、標記排除 4 個異常門架日\n彙整為 15 分鐘／1 小時資料 ＋ 195 萬筆路段基準表",
        size=16.5,
        color=C_INK,
        line_spacing=1.5,
    )

    add_dark_banner(
        s,
        5.55,
        "修正期中異常",
        "抓出 107 年 10 月原始資料異常 → 該年短途占比 40.9% 修正為 35.6%（103 年 eTag 補齊 93.7%）",
    )
    set_notes(
        s,
        "【第 2 段｜報告人：A 羅德銘｜2-2 清洗流程（約 40 秒）】\n"
        "報表有三種檔名、新舊兩種格式，表頭又是多層合併儲存格，所以程式不寫死欄位，而是讀合併儲存格把表頭還原，再整理成一張長表。重複檔和重複頁去掉後剩 12 萬筆，存成 Parquet。我們做了 27 項檢核，包括月報加總等於年報、南下加北上等於路線合計，22 項完全通過；有差異的 5 項都查到原因，其中一項是 107 年 10 月的原始資料異常，也順便修正了期中報告的一個數字。門架資料 31 天每天 288 個時段都齊全，整理成 15 分鐘的路段時段基準表，給後面的瓶頸分析和模擬當參考線。",
    )

    # 07 資料看見的現象
    s = blank_slide(prs)
    add_header(s, "02｜資料看見的現象", "假日車多 8%、連假多 18%，塞車從上下班尖峰移到白天", 7)
    add_stat(s, MX, 1.62, 4.7, "+19.2%", "12 年通行費穩定成長", "212.5 → 253.4 億元（國 1、3 占里程 97%）", C_PRIMARY, 42)
    add_line(s, MX, 3.36, MX + 4.4, 3.36, color=C_RULE, width_pt=0.7)
    add_stat(s, MX, 3.58, 4.7, "+17.7%", "端午連假車流量比平日多", "一般假日 +7.7%；連假改塞白天、擴及中南部", C_ACCENT, 42)
    add_line(s, MX, 5.26, MX + 4.4, 5.26, color=C_RULE, width_pt=0.7)
    add_text(
        s,
        MX,
        5.48,
        4.7,
        1.20,
        "短途占比與免費天數相關 r = 0.97\n屬統計口徑現象，不拿來誤判行為",
        size=15.5,
        bold=True,
        color=C_INK,
        line_spacing=1.42,
    )

    add_chart_plate(s, "A_fig7_speed_heatmap_國1.png", 5.82, 1.50, 6.72, 5.36)
    set_notes(
        s,
        "【第 2 段｜報告人：A 羅德銘｜2-3 資料告訴我們什麼（約 40 秒）】\n"
        "從報表看，收入和延車公里這 12 年都成長約兩成，車流集中在國 1、國 3。右邊是國 1 的車速熱力圖，越深越慢，三欄依序是平日、一般假日和端午連假：平日塞在北部和南部都會區的早晚尖峰；一般假日早上的尖峰已經不明顯，車量比平日多 7.7%；到了端午連假，改成上午到傍晚塞，而且範圍延伸到中南部，車量比平日多將近兩成。另外提醒一點，月報裡的短途占比幾乎跟免費天數成正比，比較像統計方式造成的，所以我們不拿它推論行為。至於哪幾段最嚴重、是不是從早塞到晚，接下來請涵翔說明。（轉場給 B）",
    )

    # -------------------------------------------------------------------------
    # 第 3 段（B 張涵翔）：08–11
    # -------------------------------------------------------------------------

    # 08 哪裡最常塞？
    s = blank_slide(prs)
    add_header(s, "03｜問題一：哪裡最常塞？", "105 個常塞路段：平日塞上下班，假日和連假改塞白天", 8)
    # 數字與第 9 頁（48／63、27／74）同一口徑：B_bottleneck_list.csv 依日別計的瓶頸路段數
    # 顏色對應下圖 B_fig2 的曲線：平日尖峰型＝綠、連假瓶頸型＝藍（08_bottleneck.py 的 C3、C1）
    C_FIG_WEEKDAY = RGBColor(0x00, 0x8C, 0x6E)   # 圖中綠 #00b894 加深，白底字較清楚
    C_FIG_HOLIDAY = RGBColor(0x25, 0x7D, 0xE0)   # 圖中藍 #257de0
    # 三種日別（平日／一般假日／連續假期）與第 5 頁日期表、下圖三欄一致；三者會重疊，不重複合計 105 段
    bw = (CW - 3 * 0.15) / 4
    for i, (val, label, sub, col) in enumerate([
        ("105 段", "常態瓶頸（占 1/3）", "三種日別不重複合計\n27 段三種日子都塞", C_INK),
        ("63 段", "平日瓶頸", "北部與高雄都會區\n早 7–9 時、晚 17–18 時", C_FIG_WEEKDAY),
        ("53 段", "一般假日瓶頸", "北部、桃竹為主\n10–11 時、16–17 時", C_SUB),
        ("74 段", "連假瓶頸", "擴及中部（21 段）\n10–11 時、15–17 時", C_FIG_HOLIDAY),
    ]):
        add_stat(s, MX + i * (bw + 0.15), 1.48, bw, val, label, sub, col, 36)

    add_text(
        s, MX, 3.38, CW, 0.32,
        "下圖：全線 315 段依 24 小時壅塞曲線分群（K-means，k＝3），得到平日尖峰型 57 段、連假瓶頸型 39 段、順暢型 219 段（群中心曲線）",
        size=12.5, color=C_SUB, line_spacing=1.0,
    )
    add_chart_plate(s, "B_fig2_cluster_profiles.png", MX, 3.72, CW, 3.18)
    set_notes(
        s,
        "【第 3 段｜報告人：B 張涵翔｜3-1 瓶頸路段辨識（約 50 秒）】\n"
        "我負責的是統計建模。第一個問題是「哪裡、什麼時候塞」。我們用 A 整理好的 31 天門架車速，把 315 個路段每 15 分鐘的車速和 60 公里比較，一半以上的日子都塞的時段就算瓶頸，總共找到 105 個瓶頸路段，大約占三分之一。分日別看，平日有 63 段，集中在北部和高雄都會區，早上 7 到 9 點、傍晚 5 到 6 點兩個尖峰；一般假日有 53 段，連假有 74 段，早上的通勤尖峰都不見了，改成上午 10、11 點和下午 3 到 5 點最塞，連假還延伸到中部。三種日子會重疊，有 27 段三種日子都塞，不重複算起來是 105 段。下面這張圖是把全線 315 段依 24 小時壅塞曲線分群，綠線是平日尖峰型，藍線是連假瓶頸型，兩種塞法的時間完全不同。這證實期中提出的「壅塞型態分化」，也代表價格工具必須分日別設計。這 105 段裡塞車的時段，就是後面模擬要調價的對象；但車移出去有沒有地方放，要看下一頁。",
    )

    # 09 車移出去有位子放嗎？
    s = blank_slide(prs)
    add_header(s, "03｜問題二：車移出去有位子放嗎？", "平日塞車前後還有空位，連假前後幾乎都滿了", 9)
    add_chart_plate(s, "B_fig4_shift_capacity.png", MX, 1.54, 7.15, 5.26)

    rx = 8.28
    rw = 13.333 - MX - rx
    # 三種日別都列出（與第 8 頁、圖中列名一致）；一般假日介於兩者之間
    add_stat(s, rx, 1.62, rw, "48／63", "平日：前後有一成以上空位", "鄰近只用 66%，適合尖峰加價（方案 A）", C_PRIMARY, 34)
    add_line(s, rx, 3.24, rx + rw, 3.24, color=C_RULE, width_pt=0.8)
    add_stat(s, rx, 3.38, rw, "26／53", "一般假日：約一半有空位", "鄰近用 75%，排名最高第 22 名", C_SUB, 34)
    add_line(s, rx, 5.00, rx + rw, 5.00, color=C_RULE, width_pt=0.8)
    add_stat(s, rx, 5.14, rw, "27／74", "連假：前後幾乎沒空位", "鄰近已用 78%，須拉大時間範圍（方案 B）", C_ACCENT, 34)
    set_notes(
        s,
        "【第 3 段｜報告人：B 張涵翔｜3-2 替代時段容量（約 40 秒）】\n"
        "光知道哪裡塞還不夠，還要知道車流移出去之後有沒有地方放。我們把瓶頸前後兩小時的流量和容量相比：平日 63 個瓶頸中有 48 個，前後時段還有一成以上的空間；一般假日介於中間，53 個裡約一半還有空間；連假 74 個瓶頸中有 27 個幾乎沒有空間。所以平日適合尖峰差異化費率；一般假日塞得比平日輕、空位也比較少，排名最前面的是第 22 名，沒有進入方案 A；連假則要把價差拉到更大的時間範圍，例如引導到夜間。",
    )

    # 10 怎麼測漲價／打折有沒有用？
    s = blank_slide(prs)
    add_header(s, "03｜問題三：怎麼測價格有沒有用？", "用端午連假「打八折」和「05:00 收費」測用路人反應", 10)
    add_text(s, MX, 1.50, 5.7, 0.42, "設計一｜國 3 打八折 vs 平行國 1（DID／DDD）", size=15.5, bold=True, color=C_PRIMARY)
    add_text(s, MX + 6.0, 1.50, 5.7, 0.42, "設計二｜凌晨 05:00 免費結束前後斷點", size=15.5, bold=True, color=C_ACCENT)

    add_chart_plate(s, "B_fig5_event_study.png", MX, 2.02, CW, 4.02)
    add_dark_banner(
        s,
        6.18,
        "關鍵發現",
        "連假前一天（6/7）沒打折國 3 一樣車多 → 不能全算在八折上，須用夜間免費（DDD）扣除",
    )
    set_notes(
        s,
        "【第 3 段｜報告人：B 張涵翔｜3-3 價格反應估計方法（約 60 秒）】\n"
        "第二個問題是用路人對價格多敏感。原本規劃用國 5 試辦，但 TDCS 最早只到 2021 年，所以改用端午連假的兩個價格變化。第一個是國 3 新竹到燕巢打八折，我們比較國 3 和平行的國 1；第二個是凌晨 5 點恢復收費，看 5 點前後車流有沒有斷層。這張圖是每天國 3 相對國 1 的差異，連假三天明顯上升。但請注意 6 月 7 號，連假前一天沒有打折，差異一樣高。這告訴我們，國 3 變多不一定是因為便宜，也可能是連假長途旅客本來就走國 3，或國 1 塞車才改道，所以我們再用夜間兩條路都免費的時段扣掉這部分。",
    )

    # 11 實證結果：價格彈性
    s = blank_slide(prs, C_WHITE)
    add_rect(s, 0.0, 0.0, 5.55, 7.5, C_INK_BG)
    add_line(s, MX, 0.52, MX + 0.45, 0.52, color=C_ACCENT_SOFT, width_pt=2.5)
    add_text(s, MX + 0.56, 0.41, 4.0, 0.28, "03｜價格敏感度結論", size=11.5, bold=True, color=C_ACCENT_SOFT)
    add_text(s, MX, 0.84, 4.3, 0.90, "用路人短期對價格\n其實不太敏感", size=24, bold=True, color=C_DARK_TEXT, line_spacing=1.22)

    add_text(s, MX, 1.92, 4.3, 1.15, "−0.10", size=64, bold=True, color=C_ACCENT_SOFT, line_spacing=1.0)
    add_text(s, MX, 3.12, 4.3, 0.38, "建議模擬主情境彈性", size=16.5, bold=True, color=C_DARK_TEXT)
    add_text(s, MX, 3.52, 4.3, 0.36, "敏感度範圍：0（無感）～ −0.48（上限）", size=13.5, color=C_DARK_SUB)

    add_line(s, MX, 4.08, 4.85, 4.08, color=C_DARK_RULE, width_pt=0.8)
    add_points(
        s,
        MX,
        4.30,
        4.45,
        2.55,
        [
            ("國 3 八折：", "扣掉非價格因素後效果 ≈ 0"),
            ("05:00 斷點：", "小客車約 9% 提前過（−0.05）"),
            ("國 5 試辦：", "加價五成僅減 3.2%（−0.08）"),
            ("聯結車剛性：", "路線反應最小（−0.09）"),
        ],
        size=14.5,
        space_after=11,
        lead_color=C_DARK_TEXT,
        body_color=C_DARK_SUB,
        bullet_color=C_ACCENT_SOFT,
    )
    add_chart_plate(s, "B_fig8_elasticity.png", 5.88, 0.85, 6.75, 5.90, pad=0.10, with_plate=False)
    add_footer(s, 11, dark_left=True)
    set_notes(
        s,
        "【第 3 段｜報告人：B 張涵翔｜3-4 結果：價格彈性很小（約 60 秒）】\n"
        "結果整理在這裡。單看國 3 八折，彈性是負 0.48，但這是上限；扣掉夜間的差異、控制國 1 塞車之後，八折本身的效果接近 0。5 點恢復收費時，小客車大約有 9% 提前在 5 點前通過，換算彈性負 0.05；國 5 試辦加價五成、尖峰只減 3.2%，換算負 0.08。三個來源都指向同一件事：國道用路人短期內對價格不太敏感。我們建議模擬用負 0.1，並以 0 到負 0.48 做敏感度分析，這些數字已經交給 C 做情境模擬。",
    )

    # -------------------------------------------------------------------------
    # 第 4 段（C 蔡豐隆）：12–14（完全對齊 slides/第4段_模擬結果_投影片與講稿.md）
    # -------------------------------------------------------------------------

    # 12 先調哪裡？──調價優先順序
    s = blank_slide(prs)
    add_header(s, "04｜先調哪裡？調價優先順序", "價格先對準「天天塞、前後有空間」的平日尖峰", 12)
    add_chart_plate(s, "C_fig5_調價優先順序.png", MX, 1.54, 7.15, 5.26)

    rx = 8.28
    rw = 13.333 - MX - rx
    add_stat(s, rx, 1.66, rw, "20／20", "前 20 名全在平日早晚尖峰", "集中於 11 段：主在國 1 南 2.9–15.3K、國 3 北 20.1–39.4K", C_PRIMARY, 48)
    add_line(s, rx, 3.60, rx + rw, 3.60, color=C_RULE, width_pt=0.8)
    add_points(
        s,
        rx,
        3.84,
        rw,
        2.95,
        [
            ("輸入都來自 B：", "瓶頸 576 格（第 8 頁）、前後空位（第 9 頁）、彈性 −0.1（第 11 頁）"),
            ("打分規則：", "重現率 0.4＋敏感度 0.3＋承接 0.3。彈性全線同值，實際由重現率與承接決定"),
            ("連假排較後：", "前後時段都滿了，移峰沒位子放"),
            ("排名很穩：", "換 5 組權重相關均 > 0.9，前 10 留 7"),
        ],
        size=14.0,
        space_after=9,
    )
    set_notes(
        s,
        "【第 4 段｜報告人：C 蔡豐隆｜4-1 調價優先順序（約 45 秒）】\n"
        "我負責模擬。第一步是決定「先調哪裡」。我們用的三樣東西都來自涵翔：第 8 頁的瓶頸時段，落在模擬範圍內的共 576 格；第 9 頁瓶頸前後的空位；第 11 頁的彈性負 0.1。每一格用塞得規不規律、價格敏感度、前後有沒有空間接住移出來的車三項加權打分；因為彈性是全線同一個值，排名實際上由重現率和承接空間決定。結果前 20 名全部是平日上下班尖峰，主要在國 1 南下 3 到 15 公里、國 3 北上 20 到 39 公里的早尖峰；其中 3 段在分群時屬於順暢型，因為只塞一兩個小時、前後又有空位，反而最適合加價。連假雖然最塞，但前後時段也滿了，加價只是把車推到一樣塞的時段，所以排在後面。換五組權重，前十名至少保留七名，排名相當穩定。",
    )

    # 13 方案 A 與 B 模擬結果（頂部一眼對照 A/B 定義 + 底部各 1 句超短大字）
    s = blank_slide(prs)
    add_header(s, "04｜情境模擬：方案 A（尖峰 +50%）vs 方案 B（離峰 −20%、連假 +30%）", "方案 A 收入不減、尖峰提速；方案 B 回饋過寬少收錢", 13)
    half = (CW - 0.45) / 2

    add_text(s, MX, 1.50, half, 0.38, "財務結果｜A 穩定增收，B 未過收入底線", size=16.5, bold=True, color=C_INK)
    add_chart_plate(s, "C_fig1_收入變化_AB.png", MX, 1.96, half, 3.92)
    add_text(
        s,
        MX,
        6.08,
        half,
        0.55,
        "A 增收 +0.3 億（+0.13%）｜B 減收 −0.54 億（−0.24%）",
        size=15.5,
        bold=True,
        color=C_ACCENT,
    )

    rx2 = MX + half + 0.45
    add_text(s, rx2, 1.50, half, 0.38, "交通結果｜車速改善集中加價時段（BPR）", size=16.5, bold=True, color=C_INK)
    add_chart_plate(s, "C_fig3_加價時段車速變化.png", rx2, 1.96, half, 3.92)
    add_text(
        s,
        rx2,
        6.08,
        half,
        0.55,
        "A 流量 −5%、提速至 35.6 km/h（最高 40.5）",
        size=15.5,
        bold=True,
        color=C_PRIMARY,
    )
    set_notes(
        s,
        "【第 4 段｜報告人：C 蔡豐隆｜4-2 方案 A、B 模擬結果（約 55 秒）】\n"
        "方案 A 只對這前 20 個尖峰時段加價五成。用 B 的彈性負 0.1，加價時段車流少 5%，車速從 34 提高到 35.6 公里；移出的車有一半挪到前後兩小時，但不會超過容量九成。收入一年多 0.3 億。方案 B 是離峰打八折、連假瓶頸加價三成，但離峰少收的比較多，一年少 0.5 億，沒過收入底線。細線是彈性 0 到負 0.48 的範圍：收入方向都不變，車速卻可能從不變到提高 6.5 公里，所以交通效果要靠試辦校正。",
    )

    # 14 方案 C：免費里程 20 → 10 公里
    s = blank_slide(prs)
    add_header(s, "04｜情境模擬：方案 C（免費 20 → 10 公里）", "方案 C 每年可增收約 46 億元，但負擔落在短途用路人", 14)
    add_stat(s, MX, 1.48, 5.5, "+45.9 億元", "C-增收年增金額（+18.1%）", "範圍 41.9～46.9 億；中立版費率降為 ×0.844", C_PRIMARY, 42)
    add_stat(s, MX + 6.1, 1.48, 5.6, "29 萬／日", "10–20 km 由免費變成付費", "20–50 km 負擔大增 +61%；>200 km 僅 +3.5%", C_ACCENT, 42)

    add_chart_plate(s, "C_fig7_方案C里程負擔.png", MX, 3.32, CW, 3.56)
    set_notes(
        s,
        "【第 4 段｜報告人：C 蔡豐隆｜4-3 方案 C：免費里程 20 → 10 公里（約 50 秒）】\n"
        "方案 C 把每天 20 公里免費降成 10 公里。費率不變，一年可多收約 46 億，接近 113 年實收的兩成，彈性怎麼變都還有 42 億以上；改道或取消的車只占 0.6%。但看這張圖，每人多付的金額都是 6 到 13 元，換成比例，20 到 50 公里的短途族多付六成，200 公里以上只多 3.5%。改成收入中立，就變成長途少付、短途多付。所以方案 C 是財務和公平的取捨。三個方案怎麼選、怎麼試辦，請 E 說明。（轉場給 E）",
    )

    # -------------------------------------------------------------------------
    # 第 5 段（E 尹俊程）：15–18
    # -------------------------------------------------------------------------

    # 15 方案篩選總表
    s = blank_slide(prs)
    add_header(s, "05｜方案篩選評估", "守住「不減收」底線：方案 A 先試辦，方案 B 須調回饋", 15)
    add_clean_table(
        s,
        MX,
        1.70,
        CW,
        4.02,
        ["收費方案", "年收入變化", "底線檢核", "主要優缺點", "推動定位"],
        [
            ["方案 A\n平日尖峰加價 +50%", "+0.13%\n(+0.3 億)", "通過", "提速 +1.6～6.5 km/h\n各車種負擔增幅 < 0.2%", "首選第一階段試辦"],
            ["方案 B\n離峰回饋＋連假加價", "−0.24%\n(−0.54 億)", "未通過", "離峰回饋太寬致少收\n連假前後沒空位", "回饋縮小至 −10% 再議"],
            ["方案 C-增收\n免費里程 20→10 km", "+18.1%\n(+45.9 億)", "通過", "增收最強，但短途\n10–50 km 衝擊最大", "財務選項（須搭配套）"],
            ["方案 C-中立\n免費減半、費率×0.84", "0.0%\n(±0.2 億內)", "條件通過", "長途省 12–48 元\n短途多付 5–7 元", "費率調整（須溝通）"],
        ],
        col_widths=[2.3, 1.85, 1.35, 3.2, 3.0],
        font_size=15.0,
        highlight_rows={0: C_PRIMARY, 1: C_ACCENT},
        right_cols={1},
    )
    add_dark_banner(
        s,
        6.08,
        "配套建議",
        "方案 A 大客車負擔增幅相對最高（+0.17%）→ 試辦時建議國道客運豁免加價，鼓勵搭公運",
    )
    set_notes(
        s,
        "【第 5 段｜報告人：E 尹俊程｜第 15 頁 5-1 方案篩選（約 45 秒）】\n"
        "謝謝豐隆的模擬結果。接下來由我負責最後一段：從這些模擬數字裡，挑出真的可以做的方案。\n"
        "我們設了一條很清楚的底線——不管怎麼改，國道收入都不能比現在少。大家看這張表就能一眼分辨三個方案：\n"
        "第一，方案 A（尖峰加價）最穩。不管用路人反應大或小，收入都會小賺 0.3 億，塞車時段車速也能拉起來，而且對各種車的影響都不到 0.3%，是最適合先試辦的。只是大客車受的影響相對高一點，所以我們建議讓國道客運豁免加價，鼓勵大家搭客運。\n"
        "第二，方案 B 因為離峰打折給太寬，一年反而少收約 5 千多萬，沒過底線，所以要先把回饋從兩成縮成一成再討論。\n"
        "第三，方案 C 把免費里程砍半，一年能多收將近 46 億、賺最多，但壓力全落在每天開 10 到 50 公里的短途通勤族身上，不能直接硬推，一定要搭配通勤月票這類配套。",
    )

    # 16 法規與 ETC 實務可行性
    s = blank_slide(prs, C_PAPER)
    add_rect(s, 0.0, 0.0, 6.666, 7.5, C_INK_BG)

    add_line(s, MX, 0.52, MX + 0.45, 0.52, color=C_ACCENT_SOFT, width_pt=2.5)
    add_text(s, MX + 0.56, 0.41, 4.8, 0.28, "05｜實務可行性：法規面", size=11.5, bold=True, color=C_ACCENT_SOFT)
    add_text(s, MX, 1.08, 5.2, 0.65, "不用修母法", size=36, bold=True, color=C_DARK_TEXT)
    add_line(s, MX, 1.98, 5.90, 1.98, color=C_DARK_RULE, width_pt=0.8)
    add_points(
        s,
        MX,
        2.42,
        5.25,
        4.1,
        [
            ("《公路法》第 24 條：", "已授權依路段、時段、里程訂差別費率。"),
            ("核定流程（辦法第 4 條）：", "高公局擬案 → 交通部核定 → 財政部同意。"),
            ("事前公告：", "法定前 20 天，建議前 60 天宣導。"),
        ],
        size=17.5,
        space_after=32,
        lead_color=C_DARK_TEXT,
        body_color=C_DARK_SUB,
        bullet_color=C_ACCENT_SOFT,
    )

    rx = 7.38
    rw = 13.333 - MX - rx
    add_text(s, rx, 1.08, rw, 0.65, "不用蓋新門架", size=36, bold=True, color=C_PRIMARY)
    add_line(s, rx, 1.98, 13.333 - MX, 1.98, color=C_RULE, width_pt=0.8)
    add_points(
        s,
        rx,
        2.42,
        rw,
        4.1,
        [
            ("現有 ETC 門架直接支援：", "國 5 試辦與連假國 3 八折已驗證可行。"),
            ("現行費率完全相符：", "20 km 免費、1.2／1.5／1.8 元與 75 折一致。"),
            ("上路前三檢核：", "明定過門架時點、扣抵順序與看板揭露。"),
        ],
        size=17.5,
        space_after=32,
        bullet_color=C_PRIMARY,
    )
    add_footer(s, 16, dark_left=True)
    set_notes(
        s,
        "【第 5 段｜報告人：E 尹俊程｜第 16 頁 5-2 法規與系統可行性（約 40 秒）】\n"
        "那大家可能會問：方案 A 聽起來不錯，但實務上推得動嗎？會不會卡在修法或蓋新設備？答案是兩個都不用！\n"
        "左邊看法規面：我們直接查了全國法規資料庫，《公路法》第 24 條老早就授權交通部可以依路段、時段和里程訂差別費率，所以完全不用修母法。只要照管理辦法第 4 條，高公局提計畫、交通部核定、財政部同意，上路前 20 天公告就行；實務上我們建議提早兩個月宣導，讓通勤族有心理準備。\n"
        "右邊看系統面：全線既有 ETC 門架本來就做得到，以前國 5 試辦跟連假國 3 打八折都跑過，硬體不用花錢重蓋。上路前只要把『幾點算加價、20 公里免費怎麼扣』講清楚，再透過交流道前面的電子看板提前提醒用路人就好。",
    )

    # 17 試辦走廊與退場紅線（原生大字編輯式四步驟＋閉環校正條，後排也能秒懂！）
    s = blank_slide(prs)
    add_header(s, "05｜試辦與退場設計", "先選北部兩條早尖峰試辦 3–6 個月，用實測修正模型", 17)

    pilot_steps = [
        ("01", "公告與準備", "前 60 天預告宣導\nETC 設定＋省道號誌協調", C_PRIMARY),
        ("02", "北部核心試辦", "國 1 南下 2.9–15.3K\n國 3 北上 20.1–39.4K\n（30.1–33.8K 不加價）\n早尖峰 +50%（客運豁免）", C_PRIMARY),
        ("03", "雙週／月監測", "追蹤收入、車速、流量\n鄰近 v/c 與平行省道速率", C_PRIMARY),
        ("04", "達標或退場", "達標 → 擴大第二階段\n觸及紅線 → 調降或退場", C_ACCENT),
    ]
    pw = (CW - 0.9) / 4
    for i, (num, phead, pdesc, col) in enumerate(pilot_steps):
        px = MX + i * (pw + 0.30)
        add_text(s, px, 1.62, pw, 0.58, num, size=34, bold=True, color=col)
        add_line(s, px, 2.28, px + pw, 2.28, color=col, width_pt=2.8)
        add_text(s, px, 2.46, pw, 0.38, phead, size=18.0, bold=True, color=C_INK)
        add_text(s, px, 2.92, pw, 1.48, pdesc, size=14.0, color=C_SUB, line_spacing=1.45)

    # 閉環校正深墨橫條
    add_dark_banner(
        s,
        4.68,
        "閉環校正",
        "試辦第 1、3 個月重跑 DID 抓真實通勤彈性 → 回輸模擬模型，修正下一階段費率與路段",
    )

    # 底部兩大實務保證
    add_text(
        s,
        MX,
        5.66,
        5.7,
        1.10,
        "為何選這 7 路段？\n前後 2 小時容量只用 48–70%，移出車流放得下",
        size=15.5,
        bold=True,
        color=C_PRIMARY,
        line_spacing=1.42,
    )
    add_line(s, 6.75, 5.68, 6.75, 6.72, color=C_RULE, width_pt=0.8)
    add_text(
        s,
        7.02,
        5.66,
        5.5,
        1.10,
        "明確退場紅線（絕不硬做）\n連 2 月減收 或 平行省道連 2 週降速 > 25%",
        size=15.5,
        bold=True,
        color=C_ACCENT,
        line_spacing=1.42,
    )
    set_notes(
        s,
        "【第 5 段｜報告人：E 尹俊程｜第 17 頁 5-3 試辦走廊與退場紅線（約 50 秒）】\n"
        "再來，既然前面涵翔和豐隆都提到，我們現在還沒辦法百分百確定通勤族到底多怕漲價，那最安全、最科學的做法，就是先小規模試辦，再用真實數據回頭修正模型。\n"
        "我們從前面排名的 20 個時段裡，挑出北部兩條前後時段還很空的早尖峰走廊——國 1 南下 2.9 到 15.3 公里，以及國 3 北上 20.1 到 39.4 公里、中間不塞的安坑一帶不加價，總共 7 個路段，先試辦 3 到 6 個月。這幾段前後時段的容量都只用到五到七成，把車移出去絕對放得下。\n"
        "更重要的是，我們把退場紅線先寫死：每兩週看車速、每個月看收入。只要連續兩個月少收錢，或是造成旁邊的省道連續兩週降速超過 25%，我們就立刻調降加價幅度，甚至直接退場，不會硬做到底；如果效果好，就把實測抓到的真實彈性丟回模型，規劃下一階段。",
    )

    # 18 結尾與三步走建議（極簡純粹左欄留白＋右欄三步走）
    s = blank_slide(prs, C_PAPER)
    add_rect(s, 0.0, 0.0, 4.35, 7.5, C_INK_BG)
    add_line(s, MX, 1.85, MX + 0.65, 1.85, color=C_ACCENT_SOFT, width_pt=3.0)
    add_text(s, MX, 2.10, 3.0, 0.34, "CONCLUSION", size=12.5, bold=True, color=C_ACCENT_SOFT)
    add_text(s, MX, 2.54, 3.2, 1.15, "三步走\n政策建議", size=36, bold=True, color=C_DARK_TEXT, line_spacing=1.22)
    add_line(s, MX, 4.88, 3.55, 4.88, color=C_DARK_RULE, width_pt=0.8)
    add_text(s, MX, 5.18, 3.2, 0.48, "感謝聆聽｜歡迎提問", size=19, bold=True, color=C_ACCENT_SOFT)
    add_footer(s, 18, dark_left=True)

    rx = 4.92
    rw = 13.333 - MX - rx
    roadmap = [
        ("01", "短期｜第 1 年", "北部早尖峰試辦方案 A（國道客運豁免）", "用 3–6 個月實測抓出真實通勤彈性，同時守住不減收與省道回堵紅線。", C_PRIMARY),
        ("02", "中期｜第 2–3 年", "依實測擴充路段、修正推動方案 B", "將方案 B 離峰回饋下修至 −10%、拉大連假夜間價差，確保跨過收入底線。", C_INK),
        ("03", "中長期｜財務永續", "補齊 M06A 旅次後審慎評估方案 C", "若國道基金有長期缺口，搭通勤月票分階段調整（20→15→10 km）。", C_ACCENT),
    ]
    for i, (num, term, head_r, desc_r, col) in enumerate(roadmap):
        py = 1.05 + i * 1.62
        add_text(s, rx, py, 0.78, 0.60, num, size=30, bold=True, color=col)
        add_text(s, rx + 0.92, py + 0.04, rw - 0.92, 0.32, term, size=13, bold=True, color=col)
        add_text(s, rx + 0.92, py + 0.36, rw - 0.92, 0.40, head_r, size=18, bold=True, color=C_INK)
        add_text(s, rx + 0.92, py + 0.80, rw - 0.92, 0.64, desc_r, size=14, color=C_SUB, line_spacing=1.35)
        if i < 2:
            add_line(s, rx, py + 1.48, 13.333 - MX, py + 1.48, color=C_RULE, width_pt=0.7)

    add_line(s, rx, 5.96, 13.333 - MX, 5.96, color=C_INK, width_pt=1.0)
    add_text(
        s,
        rx,
        6.12,
        rw,
        0.78,
        "研究限制：僅涵蓋 113 年端午單一連假、無 103 年國 5 門架資料；本專案程式已模組化，補齊多連假與 M06A 旅次後即可重跑更新。",
        size=12.5,
        color=C_SUB,
        line_spacing=1.38,
    )
    set_notes(
        s,
        "【第 5 段｜報告人：E 尹俊程｜第 18 頁 5-4 三步走結論與結尾（約 45 秒）】\n"
        "最後幫大家把整份報告濃縮成三步走的建議。\n"
        "我們用 12 年報表和三千多萬筆門架資料證明了兩件事：第一，平日塞北部、連假塞中南部，兩種塞車不能用同一招解；第二，用路人短期對價格其實不太敏感，彈性只有負 0.1 左右。\n"
        "所以我們建議分三步慢慢推：\n"
        "第一步，短期第一年：先在北部早尖峰試辦方案 A，國道客運豁免加價，用實測抓出真實彈性。\n"
        "第二步，中期兩到三年：確定有效再擴充路段；同時把方案 B 的離峰回饋縮到一成、拉大連假夜間價差，守住收入底線。\n"
        "第三步，中長期：等補齊旅次資料，如果國道基金真的有財務壓力，再搭配通勤月票，分階段把免費里程從 20 公里慢慢調降。\n"
        "以上就是我們這組的報告，謝謝老師跟各位同學！接下來如果有任何問題，歡迎提出，我們會依照各自負責的部分來回答。",
    )

    # -------------------------------------------------------------------------
    # 為第 2 頁目錄的 5 個篇章加上內部投影片跳轉超連結（保留原始字色、無底線）
    # -------------------------------------------------------------------------
    toc_slide = prs.slides[1]
    toc_targets = [2, 4, 7, 11, 14]  # 對應第 3、5、8、12、15 頁（0-based index）
    rx = 5.05
    row_w = 13.333 - MX - rx
    for i, target_idx in enumerate(toc_targets):
        ty = 1.22 + i * 1.08
        hit = toc_slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            Inches(rx),
            Inches(ty - 0.08),
            Inches(row_w),
            Inches(0.76),
        )
        hit.shadow.inherit = False
        hit.fill.background()
        hit.line.fill.background()
        hit.click_action.target_slide = prs.slides[target_idx]

    SLIDE_DIR.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUT_PPTX))
    return OUT_PPTX


if __name__ == "__main__":
    out = build_all_slides()
    print(f"已產出 {TOTAL_SLIDES} 張五人完整整合簡報：{out.relative_to(ROOT)}（大小：{out.stat().st_size / 1024:.1f} KB）")
