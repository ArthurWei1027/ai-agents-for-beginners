# 架構、判定規則與部署計畫

## 三行（使用者確認）

- 目標：隨時監控 TPE 出發到上海、北京、曼谷、胡志明、河內、峴港、富國島、東京、大阪、福岡的機票價格；低於基準或異常低價時用 LINE 官方帳號通知；研究 BK 的點數→里程→商務艙方法並融入工具。
- 成功標準：有一套自動執行的監控系統 + 能收到 LINE 通知；附 BK 方法研究文件。
- 取捨：零月費優先（SerpApi 免費 250 次/月 + 非官方 `fast-flights`），接受偶爾抓不到；跑在 GitHub Actions；程式碼放獨立 repo，本 repo 只留研究文件。

## 系統流程

```mermaid
flowchart LR
  cron[GitHubActionsCron_每6小時] --> scan[scan]
  scan --> explore[SerpApi_explore_每次1國_輪詢日泰越中]
  scan --> ff[fast_flights_每航線3日期_免費]
  scan --> biz[fast_flights_商務艙_每次2航線]
  explore --> store[(data/prices.csv)]
  ff --> store
  biz --> store
  store --> bench[Benchmark_中位數_zscore_Google區間_底價]
  bench --> confirm[SerpApi_google_flights_精查2候選_price_insights]
  confirm --> filt[AlertFilter_航線24h冷卻_再降5%例外]
  biz --> miles[miles_value_每點價值]
  filt --> line[LineNotifier_一則Flex彙整]
  miles --> line
  line --> user[LINE官方帳號_推播]
  store --> commit[workflow回寫prices.csv_state.json]
```

## 配額預算（免費方案）

| 項目 | 每次執行 | 每日（4 次） | 每月 |
|---|---|---|---|
| SerpApi explore（1 國） | 1 | 4 | 120 |
| SerpApi google_flights 精查 | ≤2（只在有候選時） | ≤8 | 實際約 30–60 |
| fast-flights 經濟艙取樣 | 16 航線 × 3 日期 = 48 | 192 | 免費 |
| fast-flights 商務艙 | 2 | 8 | 免費 |
| LINE push | ≤1（有低價才推） | ≤4 | ≤120（上限 200） |

SerpApi 達 240 次自動停用，`fast-flights` 全權接手；LINE 達 190 則停止推播。

## 判定規則

| 規則 | 條件 | 說明 |
|---|---|---|
| 相對基準 | 價格 < 60 天中位數 × 0.85，樣本 ≥ 5 | 自有歷史 |
| 統計異常 | z ≤ −2 | 自有歷史 |
| Google 基準 | `price_level == low` 或 < `typical_price_range[0]` | 只有 SerpApi 精查的觀測有 |
| 硬性底價 | 單程經濟 ≤ `floor_price` | 異常低水位（LCC 促銷級） |
| 里程比較 | 商務現金 ≤ 最低點數成本 × 點數 + 稅 | BK 每點價值法 |

去重：`route|cabin|trip|date` 與 `route|cabin|trip` 兩層 24 小時冷卻，價格再降 ≥ 5% 例外；一則訊息最多 8 筆、同航線最多 2 個日期。

## 實測（2026-09-08，`scan --dry-run --no-serpapi`）

- 16 條航線 × 3 日期 + 2 條商務 = 48 次查詢，40 筆成功，22 秒。
- 常態最低單程含稅：FUK 3,199、KIX 3,518、DMK 3,589、NRT 3,858、SGN/DAD 3,891、PVG 4,835、BKK 4,824、HAN 4,940、PEK 8,196、TSA-HND 10,279、TSA-SHA 8,625。
- 商務艙：TPE-PVG 16,968（每點 0.58 → 考慮里程）；TSA-SHA 89,766。
- 據此把 `floor_price` 設為 3,000–4,500（異常低），避免第一天就被 LCC 常態價灌爆。

## 程式碼位置與搬移

程式碼目前在本分支 `flight-deal-monitor/`（自包含，不依賴本 repo 其他檔案）。在獨立 repo 建立前，本 fork 根目錄的 `.github/workflows/flight-deal-monitor.yml` 會直接跑這個資料夾（回寫只動 `flight-deal-monitor/data/`）。搬到獨立 repo：

```bash
# 在本 repo
git subtree split -P flight-deal-monitor -b fdm-export
# 建好空 repo 後
git push git@github.com:<you>/flight-deal-monitor.git fdm-export:main
```

搬過去後 `.github/workflows/monitor.yml` 位於 repo 根目錄才會被 GitHub Actions 執行。

## 後續可做

- seats.aero Pro：已接入 scan（有 `SEATS_AERO_API_KEY` 才查；每次 2 條航線商務艙機位，附在低價通知裡）。
- 來回票模式：`sampling.trip: round-trip` + `stay_days`。
- 加 Telegram/ntfy 備援通知（免費無上限）。
- IG／Threads 內容監看：追蹤 BK 新貼文中的促銷買點資訊（另一條線，勿與票價監控混在一起）。
