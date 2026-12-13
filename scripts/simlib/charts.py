"""報告與簡報用圖表（統一配色、字型）。"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from . import config as C

COL = {"現行": "#8a8a8a", "方案A": "#257de0", "方案B": "#f47230", "方案C": "#00b894",
       "方案C-增收": "#00b894", "方案C-中立": "#7fd8c4"}
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.sans-serif": ["Noto Sans CJK TC", "Microsoft JhengHei", "PingFang TC", "Heiti TC",
                        "Arial Unicode MS", "DejaVu Sans"],
    "axes.unicode_minus": False, "font.size": 11,
    "axes.edgecolor": GRID, "axes.labelcolor": TEXT2, "xtick.color": TEXT2, "ytick.color": TEXT2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "axes.axisbelow": True, "figure.dpi": 100, "savefig.dpi": 200, "savefig.bbox": "tight",
})


def _finish(fig, ax, title, sub, sample, name):
    ax.set_title(title, loc="left", color=TEXT, fontsize=14, fontweight="bold", pad=26 + 15 * sub.count("\n"))
    ax.text(0, 1.02, sub, transform=ax.transAxes, color=TEXT2, fontsize=10)
    if sample:   # sample：暫定項目說明（例如「暫定瓶頸表、暫定彈性」）；空字串表示正式結果
        fig.text(0.99, -0.04, f"初步結果：使用{sample}，非正式結果", ha="right", va="bottom",
                 color="#c0392b", fontsize=10)
    C.FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(C.FIG_DIR / name)
    plt.close(fig)


def range_bars(summary, col, title, sub, ylabel, name, sample, pct=True, only=None):
    """每個方案一根長條（中間彈性情境），細線標出彈性區間的範圍。"""
    cases = list(summary.彈性情境.unique())
    mid = cases[len(cases) // 2]
    labels = [s for s in (only or ["方案A", "方案B", "方案C", "方案C-增收", "方案C-中立"])
              if s in summary.方案.values and summary[summary.方案 == s][col].notna().all()]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for i, s in enumerate(labels):
        d = summary[summary.方案 == s].set_index("彈性情境")[col]
        k = 100 if pct else 1
        v, lo, hi = d[mid] * k, d.min() * k, d.max() * k
        ax.bar(i, v, width=0.5, color=COL[s])
        ax.plot([i, i], [lo, hi], color=TEXT, lw=1.5)
        for y in (lo, hi):
            ax.plot([i - 0.07, i + 0.07], [y, y], color=TEXT, lw=1.5)
        y = max(hi, v, 0) if v >= 0 else min(lo, v, 0)
        v_txt = 0.0 if abs(v) < 0.05 else v      # 避免顯示 -0.0
        ax.annotate(f"{v_txt:+.1f}{'%' if pct else ''}", (i, y), xytext=(0, 6 if v >= 0 else -6),
                    textcoords="offset points", ha="center", va="bottom" if v >= 0 else "top",
                    color=TEXT, fontsize=11, fontweight="bold")
    ax.margins(y=0.15)
    ax.axhline(0, color=TEXT2, lw=1)
    ax.set_xticks(range(len(labels)), labels)
    ax.set_ylabel(ylabel)
    ax.grid(axis="x", visible=False)
    _finish(fig, ax, title, f"{sub}\n長條＝{mid}，細線＝{cases[0]} 至 {cases[-1]}", sample, name)


def hourly_profile(profiles, title, sub, name, sample):
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for s, y in profiles.items():
        ax.plot(range(24), y, color=COL[s], lw=2, label=s)
    ax.axhline(1.0, color=TEXT2, lw=1, ls="--")
    ax.text(23, 1.01, "容量", color=TEXT2, fontsize=9, ha="right", va="bottom")
    ax.set_xlim(0, 23)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=len(profiles))
    ax.set_xticks(range(0, 24, 3), [f"{h}時" for h in range(0, 24, 3)])
    ax.set_ylabel("流量／容量（v/c）")
    _finish(fig, ax, title, sub, sample, name)


def priority_bars(prio, n, name, sample):
    p = prio.head(n).iloc[::-1]
    lab = [f"{r.segment_id} {r.direction} {r.day_type} {r.hour}時" for r in p.itertuples()]
    parts = [("recurrence_contrib", "壅塞重現率", "#257de0"), ("sensitivity_contrib", "價格敏感度", "#f47230"),
             ("spare_contrib", "替代時段承接空間", "#00b894")]
    fig, ax = plt.subplots(figsize=(8, 0.32 * n + 1.6))
    left = np.zeros(len(p))
    for c, l, col in parts:
        ax.barh(range(len(p)), p[c], left=left, color=col, label=l, height=0.7, edgecolor="white", linewidth=1)
        left += p[c].values
    for i, s in enumerate(left):
        ax.text(s + 0.01, i, f"{s:.2f}", va="center", fontsize=9, color=TEXT)
    ax.set_yticks(range(len(p)), lab, fontsize=9)
    ax.set_xlabel("加權分數（0–1）")
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.6 / (0.32 * n + 1.6) - 0.08), ncol=3)
    _finish(fig, ax, f"調價優先順序（前 {n} 名）", "三項指標標準化後加權合併", sample, name)


def grouped_bars(df, cat, series, val, title, sub, ylabel, name, sample, pct=True):
    cats = list(dict.fromkeys(df[cat]))
    ss = [s for s in series if s in df.方案.values]
    w = 0.8 / len(ss)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for j, s in enumerate(ss):
        d = df[df.方案 == s].set_index(cat)[val].reindex(cats) * (100 if pct else 1)
        x = np.arange(len(cats)) + (j - (len(ss) - 1) / 2) * w
        ax.bar(x, d.values, width=w * 0.92, color=COL[s], label=s)
        for xi, v in zip(x, d.values):
            ax.text(xi, v, f"{v:+.2f}" if pct else f"{v:+.0f}", ha="center",
                    va="bottom" if v >= 0 else "top", fontsize=8, color=TEXT)
    ax.axhline(0, color=TEXT2, lw=1)
    ax.set_xticks(range(len(cats)), cats)
    ax.set_ylabel(ylabel)
    ax.grid(axis="x", visible=False)
    if len(ss) > 1:
        ax.legend(frameon=False, loc="best", ncol=len(ss))
        ax.margins(y=0.18)
    _finish(fig, ax, title, sub, sample, name)
