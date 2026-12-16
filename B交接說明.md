# B 統計建模交接說明

> B｜2026-12-13｜對應分工規劃步驟四（瓶頸路段辨識）、步驟五（價格反應估計）

## 一、交付內容

| 類別 | 檔案 | 說明 |
|---|---|---|
| 程式 | `scripts/08_bottleneck.py` | 壅塞重現率、K-means 分群、替代時段容量（約 13 秒） |
| 程式 | `scripts/09_price_response.py` | 國 3 八折 DID／DDD、05:00 時間斷點、彈性表（約 14 秒） |
| 報告 | `report/第五章_研究方法與分析架構.md` | 5.5 節情境模擬方法留給 C 補充 |
| 報告 | `report/第七章_瓶頸路段辨識.md`、`report/第八章_價格反應估計.md` | |
| 簡報 | `slides/第3段_方法與結果_投影片與講稿.md` | 4 張、3.5 分鐘、講稿與 5 題問答 |
| 圖 | `outputs/figures/B_fig1–8` | 群數選擇、分群曲線、重現率分布、替代容量、事件研究、安慰劑、05:00 斷點、彈性彙整 |
| 表 | `outputs/tables/B_*.csv` | 見下 |

重跑（在專案根目錄，需先有 A 的 `data/processed/`）：

```
pip install -r requirements.txt
python -I scripts/08_bottleneck.py
python -I scripts/09_price_response.py
```

## 二、給 C：彈性結果表 `B_elasticity_results.csv`

依分工規劃約定的格式：`路段、時段、車種、彈性類型、下限、估計值、上限`，另加 `依據`、`建議用途`。

**模擬請用第 1 列「建議模擬值（綜合判斷）」**：

| 估計值 | 下限 | 上限 |
|---:|---:|---:|
| −0.10 | −0.48 | 0.00 |

- 主情境用 −0.10；敏感度分析用 −0.48（反應最大）與 0（反應最小）。原本的暫定值 −0.1／−0.3／−0.5 可以保留作為中間情境。
- 其餘列是個別模型的估計，供報告引用；**DDD 與走廊模型出現正值**，意思是「扣除非價格因素後看不出價格效果」，不要直接拿正值模擬。
- **大客車**的估計受國道客運班表影響，不要用。
- 路線選擇彈性是「國 3 相對國 1 的分配」，時段移轉彈性只反映 05:00 附近的提前；兩者都不是總需求彈性（第八章 8.8）。

優先順序要用的另外兩項指標：

| 指標 | 檔案與欄位 |
|---|---|
| 壅塞重現性 | `B_segment_clusters.csv`：`max_rec_平日／一般假日／連續假期`、`bn_hours_*` |
| 替代承接空間 | `B_shift_capacity.csv`：`room_share_of_peak`（依 `seg`、`day_type` 合併） |
| 容量（模擬上限） | `B_segment_clusters.csv`：`capacity_pcu_h`（PCU／小時，31 天實測第 99 百分位） |
| 適用方案 | `B_segment_clusters.csv`：`cluster`（平日尖峰型 → 方案 A；連假瓶頸型 → 方案 B） |

## 三、各表欄位

| 檔案 | 一列代表 | 主要欄位 |
|---|---|---|
| `B_segment_profile.csv` | 路段 × 日別 × 小時 | `rec` 壅塞重現率、`speed` 平均車速、`pcu` 平均 PCU 流量、`n_days` |
| `B_bottleneck_list.csv` | 瓶頸路段 × 日別 | `n_hours` 瓶頸小時數、`peak_spans` 瓶頸時段、`max_rec`、`min_speed` |
| `B_shift_capacity.csv` | 瓶頸路段 × 日別 | `peak_vc`、`shoulder_hours`、`shoulder_vc`、`room_pcu`、`room_share_of_peak`、`shift_feasible` |
| `B_segment_clusters.csv` | 路段 | `cluster`、各日別 `max_rec_*`、`bn_hours_*`、`capacity_pcu_h` |
| `B_cluster_selection.csv`／`B_cluster_summary.csv` | 群數／群 | 輪廓係數；各群路段數與平均指標 |
| `B_threshold_sensitivity.csv` | 門檻 × 日別 | 40／60／80 km/h 的瓶頸路段數與路段小時數 |
| `B_did_main.csv` | 模型 | `beta`、`se`、`p_value`、`elasticity`、`el_lo`、`el_hi`、`note` |
| `B_did_by_vehicle.csv`／`B_did_by_period.csv` | 車種／時段 | DID 與 DDD 的係數與彈性 |
| `B_did_placebo.csv` | 安慰劑視窗 | 任意連續 3 個非連假日的 β |
| `B_event_study.csv` | 日 | 每日國 3 相對國 1 的係數 |
| `B_corridor_hourly.csv` | 日 × 小時 | ln(國3／國1)、國 1 壅塞指數 |
| `B_rd_daily_jumps.csv`／`B_rd_summary.csv` | 日 × 車種／車種 | 05:00 跳躍、弧彈性 |

`seg` 為「起點門架→下游門架」，`label` 為可讀的「路線 方向 起訖里程」。

## 四、需要其他人協助的事

| 對象 | 事項 |
|---|---|
| A | ① 路段的交流道名稱對照 —— ✅ 已完成（12/16）：`outputs/tables/segment_interchange.csv`，已補進第七章；② 下載 113 年中秋或 114 年春節連假的 M03A／M05A 做穩健性檢查 —— 不下載，維持研究限制（第七章 7.6、第八章 8.8）；③ M06A 旅次距離 —— 不下載（約 4.8 GB 且沒有車輛識別，算不出每車每日里程），理由見第四章 4.3.3，維持研究限制 |
| C | 第五章 5.5 節補上 BPR 參數、移出流量分配規則與收入計算；模擬改用上表建議值 —— ✅ 已完成 |
| D | ① `calendar.csv` 完成後依序重跑 06、07、08、09 —— ✅ 已完成（12/16 A 以 `calendar.csv` 重跑 06、07，B 重跑 08、09，結果不變）；② 以高公局原文核對第八章 8.1 的措施與費率，替換新聞來源 [B1]–[B3] —— ✅ 已完成（12/15） |
| E | 簡報第 3 段 4 張投影片，主要用圖 `B_fig2`、`B_fig4`、`B_fig5`、`B_fig8` |

## 五、重要發現（簡報與結論可用）

1. 105 個瓶頸路段分成兩種型態：北部都會區的「平日尖峰型」（57 段）與分布在桃竹、中部、高雄的「連假瓶頸型」（39 段）。
2. 平日瓶頸的前後時段多半還有容量（63 個中 48 個可承接），連假則有 27／74 個幾乎沒有空間。
3. 國 3 八折期間國 3 相對國 1 多了約 11%，但連假前一天沒有打折時一樣多；扣除非價格因素後，八折本身的效果接近 0。
4. 綜合三種證據，國道用路人短期價格彈性約 −0.1：小幅價差難以大量移峰，價格措施需對準有替代時段的路段。
