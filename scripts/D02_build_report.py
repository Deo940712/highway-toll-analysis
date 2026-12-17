"""
D02 報告整合：把 report/ 各章 Markdown 依章節順序合併成一份 Word 檔（D 負責）

產出：
    outputs/report/以價制量_期末報告.docx   套用 report/template/reference.docx 的格式
    outputs/report/_合併稿.md                 合併後、送進 pandoc 前的 Markdown（除錯用）

做法：
    1. 依 CHAPTERS 的順序找 report/ 下的檔案（以檔名開頭比對，例如「第七章」）；找不到的章節放「待撰寫」佔位
    2. 前處理：
       - 刪除各章開頭「> 撰寫：…」這類給組員看的說明區塊（含「撰寫：」的引用區塊）
       - <sub>／<sup> 轉成 pandoc 的上下標語法（Word 不支援 HTML 標籤）
    3. pandoc 轉成 Word：套用範本樣式、產生目錄；圖片路徑以 report/ 為基準（../outputs/figures/…）

格式要改（字型、字級、行距、標題、表格框線、頁碼）：
    用 Word 打開 report/template/reference.docx，修改「樣式」後存檔，再重跑本程式即可。
    不要在產出的 docx 裡改格式，重跑會被覆蓋。

需要 pandoc。沒有的話，在虛擬環境安裝（內含 pandoc 執行檔，不需另外安裝）：
    python -m pip install pypandoc_binary

用法（在專案根目錄）：
    python scripts/D02_build_report.py
    之後用 Word 打開產出的 docx：目錄上按右鍵 →「更新功能變數」→「更新整個目錄」，再另存 PDF。
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "report"
TEMPLATE = REPORT / "template" / "reference.docx"
OUT_DIR = ROOT / "outputs" / "report"
OUT_DOCX = OUT_DIR / "以價制量_期末報告.docx"
OUT_MD = OUT_DIR / "_合併稿.md"

# ---------------------------------------------------------------- 封面
META = {
    "title": "以價制量：國道價格敏感度與差異化收費策略",
    "subtitle": "巨量資料分析　期末報告（第五組）",
    "author": ["羅德銘、張涵翔、蔡豐隆、施昱安、尹俊程"],
    "date": "中華民國 115 年 12 月",
}

# ---------------------------------------------------------------- 章節順序
# (檔名開頭, 找不到時的佔位標題)
CHAPTERS = [
    ("摘要", "摘要"),
    ("第一章", "第一章　研究背景與動機"),
    ("第二章", "第二章　研究目的"),
    ("第三章", "第三章　問題與情境"),
    ("第四章", "第四章　資料來源與研究範圍"),
    ("第五章", "第五章　研究方法與分析架構"),
    ("第六章", "第六章　資料整理與探索性分析"),
    ("第七章", "第七章　瓶頸路段辨識"),
    ("第八章", "第八章　價格反應估計"),
    ("第九章", "第九章　差異化收費情境模擬"),
    ("第十章", "第十章　方案評估與試辦流程"),
    ("第十一章", "第十一章　結論與建議"),
    ("參考資料", "參考資料"),
    ("附錄_資料字典", "附錄　資料字典"),
    ("附錄_程式說明", "附錄　程式說明"),
    ("附錄_分工紀錄", "附錄　分工紀錄"),
]


def find_chapter(prefix):
    hits = sorted(p for p in REPORT.glob(f"{prefix}*.md")
                  # 「第一章」不可配到「第十一章」以外的誤判：要求前綴後緊接 _ 或 .md
                  if re.match(rf"{re.escape(prefix)}(_|\.md$)", p.name))
    return hits[0] if hits else None


def apply_word_markers(text):
    """Word 版與 Markdown 版的差異標記（GitHub 上看不到這些註解）：
    <!-- word:omit --> … <!-- /word:omit -->：Word 版省略（細節保留在 repo 的 Markdown 完整版）。
    <!-- word: 文字 -->：只在 Word 版出現的一段文字（例如指向完整版的說明）。"""
    text = re.sub(r"<!--\s*word:omit\s*-->.*?<!--\s*/word:omit\s*-->\n?", "", text, flags=re.S)
    text = re.sub(r"<!--\s*word:\s*(.*?)\s*-->", r"\1", text, flags=re.S)
    return text


def drop_author_notes(text):
    """刪除含「撰寫：」的引用區塊（各章開頭給組員看的說明）。"""
    out, block = [], []

    def flush():
        if block and not any("撰寫：" in b for b in block):
            out.extend(block)
        block.clear()

    for line in text.splitlines():
        if line.startswith(">"):
            block.append(line)
        else:
            flush()
            out.append(line)
    flush()
    return "\n".join(out)


def html_scripts_to_pandoc(text):
    def conv(m, mark):
        inner = m.group(1).replace(" ", "\\ ")
        return f"{mark}{inner}{mark}"
    text = re.sub(r"<sub>(.*?)</sub>", lambda m: conv(m, "~"), text)
    text = re.sub(r"<sup>(.*?)</sup>", lambda m: conv(m, "^"), text)
    return text


def break_long_code(text):
    """長檔名、路徑（`outputs/tables/...`）在 Word 裡不能斷行，會把同段文字撐成字距很大的分散對齊；
    在 / 與 _ 後面插入零寬空白，讓它可以自然換行（畫面上看不出差別）。程式碼區塊不處理。"""
    out, in_fence = [], False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        elif not in_fence:
            line = re.sub(r"`([^`\n]{16,})`",
                          lambda m: "`" + re.sub(r"([/_])", "\\1\u200b", m.group(1)) + "`", line)
        out.append(line)
    return "\n".join(out)


def disp_len(s):
    """顯示寬度：中日韓全形字算 2，其他算 1；去掉 Markdown 記號。"""
    s = re.sub(r"[`*]", "", s)
    return sum(2 if ord(ch) > 0x2E80 else 1 for ch in s)


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


PAGE_UNITS = 76   # A4 版心約可放 38 個中文字（中文字寬算 2）


def set_table_widths(text):
    """依各欄內容長度重寫表格分隔線的 - 數量，pandoc 會依比例分配欄寬（否則各欄等寬）。"""
    lines = text.splitlines()
    out, i = [], 0
    sep_re = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
    while i < len(lines):
        if i + 1 < len(lines) and lines[i].lstrip().startswith("|") and sep_re.match(lines[i + 1]):
            header, sep = lines[i], lines[i + 1]
            body = []
            j = i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                body.append(lines[j]); j += 1
            rows = [split_row(header)] + [split_row(b) for b in body]
            aligns = split_row(sep)
            n = len(aligns)
            widths, short = [], []
            for k in range(n):
                lens = [disp_len(r[k]) for r in rows if k < len(r)] or [3]
                head = disp_len(rows[0][k]) if k < len(rows[0]) else 3
                if max(lens) <= 14:            # 短欄位（數字、代號）：給足寬度，不要折行
                    w = max(lens) + 2
                    short.append(True)
                else:                          # 長文字欄位：依平均與最長的折衷
                    w = max(min(head, 24), 14, 0.5 * max(lens) + 0.5 * (sum(lens) / len(lens)))
                    short.append(False)
                widths.append(min(w, 60))
            # 短欄位以實際寬度為準，長欄位只分配剩下的版面，避免短欄位被擠到折行
            s_sum = sum(w for w, sh in zip(widths, short) if sh)
            l_sum = sum(w for w, sh in zip(widths, short) if not sh)
            if l_sum:
                room = max(PAGE_UNITS - s_sum, 14 * short.count(False))
                widths = [w if sh else max(12, w * room / l_sum) for w, sh in zip(widths, short)]
            cells = []
            for a, w in zip(aligns, widths):
                d = "-" * max(3, round(w))
                if a.startswith(":") and a.endswith(":"):
                    d = ":" + d[1:-1] + ":"
                elif a.endswith(":"):
                    d = d[:-1] + ":"
                elif a.startswith(":"):
                    d = ":" + d[1:]
                cells.append(d)
            out += [header, "|" + "|".join(cells) + "|"] + body
            i = j
        else:
            out.append(lines[i]); i += 1
    return "\n".join(out)


def find_pandoc():
    try:
        import pypandoc
        return pypandoc.get_pandoc_path()
    except Exception:
        pass
    exe = shutil.which("pandoc")
    if exe:
        return exe
    sys.exit("找不到 pandoc。請在虛擬環境執行：python -m pip install pypandoc_binary")


def yaml_meta():
    lines = ["---"]
    for k, v in META.items():
        if isinstance(v, list):
            lines.append(f"{k}:")
            lines += [f'  - "{x}"' for x in v]
        else:
            lines.append(f'{k}: "{v}"')
    lines += ['toc-title: "目錄"', "---", ""]
    return "\n".join(lines)


def main():
    if not TEMPLATE.exists():
        sys.exit(f"找不到範本 {TEMPLATE.relative_to(ROOT)}")
    parts, missing = [yaml_meta()], []
    for prefix, title in CHAPTERS:
        f = find_chapter(prefix)
        if f is None:
            missing.append(title)
            parts.append(f"# {title}\n\n（待撰寫）\n")
            continue
        text = f.read_text(encoding="utf-8-sig")
        text = break_long_code(set_table_widths(html_scripts_to_pandoc(drop_author_notes(apply_word_markers(text)))))
        if prefix == "參考資料":   # 參考資料含長網址，改用靠左、首行凸排的「Reference Text」樣式，避免字距被撐開
            head, _, body = text.partition("\n")
            text = head + "\n\n::: {custom-style=\"Reference Text\"}\n" + body.strip() + "\n:::\n"
        parts.append(text.strip() + "\n")
        print(f"  納入 {f.name}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n\n".join(parts), encoding="utf-8")

    cmd = [find_pandoc(), str(OUT_MD), "-f", "markdown+east_asian_line_breaks",
           "-o", str(OUT_DOCX), "--reference-doc", str(TEMPLATE),
           "--toc", "--toc-depth=2", "--resource-path", str(REPORT),
           "--columns=20"]   # 讓每個表格都依分隔線比例分配欄寬、撐滿版面寬度
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        sys.exit("pandoc 失敗：\n" + r.stderr)
    if r.stderr.strip():
        print("pandoc 提醒：\n" + r.stderr.strip())

    print(f"已寫出 {OUT_DOCX.relative_to(ROOT)}")
    if missing:
        print("尚未撰寫（以佔位標題代替）：" + "、".join(missing))
    print("用 Word 打開後：目錄按右鍵 →「更新功能變數」→「更新整個目錄」，再另存 PDF。")


if __name__ == "__main__":
    main()
