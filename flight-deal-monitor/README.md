# flight-deal-monitor

TPE 出發機票低價監控：上海、北京、曼谷、胡志明、河內、峴港、富國島、東京、大阪、福岡。
低於基準或異常低價時，用 **LINE 官方帳號**推播一則彙整訊息；同時依 BK 的「每點價值」法，比較商務艙現金票與里程票。

- 零月費：SerpApi 免費 250 次/月 + `fast-flights`（免費、非官方）
- 跑在 GitHub Actions（每 6 小時），價格歷史回寫到 `data/prices.csv`
- 無異常就不推播；每次執行最多一則 LINE 訊息（免費方案 200 則/月綽綽有餘）

## 架構

```
GitHub Actions cron (每 6h)
  └─ python -m flight_deal_monitor scan
       ├─ SerpApi google_travel_explore  ── 每次掃 1 個國家（輪詢日/泰/越/中），一次拿多城最低價
       ├─ fast-flights                    ── 每條航線抽 3 個出發日（免費）+ 2 條航線的商務艙現金價
       ├─ Benchmark                       ── 60 天滾動中位數 / z-score / Google 典型區間 / 硬性底價
       ├─ SerpApi google_flights          ── 精查最多 2 個候選，附 Google price_insights
       ├─ AlertFilter                     ── 同航線 24h 冷卻，除非再降 5%；每則最多 8 筆
       ├─ miles_value                     ── (商務現金 − 稅) ÷ 點數 = 每點價值 vs 取得成本 0.26–0.6
       ├─ seats.aero（選配）              ── 有 API key 才查商務艙里程機位，附在通知裡
       └─ LineNotifier                    ── Flex carousel + 文字，一次 push
```

## 安裝與本機執行

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 檢查設定
python -m flight_deal_monitor config-check

# 不用 SerpApi、不推播，只印訊息（免費、可隨時跑）
python -m flight_deal_monitor scan --dry-run --no-serpapi

# 歷史摘要 / 配額
python -m flight_deal_monitor report --days 60
python -m flight_deal_monitor quota
```

## 環境變數（GitHub Secrets）

| 變數 | 必要 | 說明 |
|---|---|---|
| `SERPAPI_KEY` | 建議 | https://serpapi.com 註冊免費帳號（250 次/月）。沒有也能跑，只用 fast-flights |
| `LINE_CHANNEL_ACCESS_TOKEN` | 推播必要 | LINE Developers → Messaging API channel → Channel access token (long-lived) |
| `LINE_USER_ID` | 推播必要 | 你的 userId（`U` 開頭 33 碼），見下方取得方式 |
| `SEATS_AERO_API_KEY` | 選配 | seats.aero Pro 的 Partner API key（個人非商業用途） |

### 建立 LINE 官方帳號並取得 userId

1. 到 https://developers.line.biz/console/ 建立 Provider → 建立 **Messaging API** channel（會同時產生一個 LINE 官方帳號）。
2. 在 channel 的「Messaging API」分頁：
   - 用手機掃 QR code 把官方帳號加為好友。
   - 「Channel access token (long-lived)」按 Issue，複製為 `LINE_CHANNEL_ACCESS_TOKEN`。
3. 取得你的 userId（任一方式）：
   - channel「Basic settings」最下方的 **Your user ID**（這是建立者本人的 userId，最快）。
   - 或設定 Webhook URL（例如 https://webhook.site 臨時網址）→ 對官方帳號傳一句話 → 在 webhook 收到的 JSON 裡看 `source.userId`。
4. 在 LINE Official Account Manager 把「回應模式」設為 Bot、關閉自動回應（避免干擾）。
5. 測試：

```bash
export LINE_CHANNEL_ACCESS_TOKEN=... LINE_USER_ID=U...
python -m flight_deal_monitor notify-test
```

### GitHub Actions

**現在（本課程 fork）**：根目錄已有 `.github/workflows/flight-deal-monitor.yml`，會在 `flight-deal-monitor/` 目錄執行。到這個 fork 的 Settings → Secrets 加入上表變數後，Actions → flight-deal-monitor → Run workflow（可勾 dry_run）即可。回寫只動 `flight-deal-monitor/data/`。

**搬到獨立 repo 後**：把這個資料夾當成 repo 根目錄（`.github/workflows/monitor.yml` 才會生效），其餘步驟相同。

1. Settings → Secrets and variables → Actions 加入上表變數。
2. Settings → Actions → General → Workflow permissions 選 **Read and write**（回寫 `data/`）。
3. Actions → flight-deal-monitor → Run workflow（可勾 dry_run）手動跑第一次。

## 設定檔

- `config/routes.yaml`：出發地、目的地與機場配對、抽樣日期範圍、基準規則、底價、配額。
  - `floor_price` 是「異常低」的硬性底價（LCC 促銷等級），不是常態便宜價；常態便宜由歷史中位數判斷。
  - `routes: [TSA-SHA]` 可指定明確配對（虹橋、羽田對松山）。
- `config/award_charts.yaml`：各城市商務艙常見／較優兌換點數與稅費、點數取得成本。改表時更新這裡。

## 判定規則

一筆觀測只要符合任一條即為「低價」：

1. 低於該航線 60 天滾動中位數 15% 以上（樣本 ≥ 5）
2. z-score ≤ −2（統計異常）
3. SerpApi `price_insights.price_level == "low"` 或低於 `typical_price_range` 下限
4. 低於 `floor_price`
5. 商務艙現金價 ≤ 里程票等值成本（最便宜點數成本 × 點數 + 稅）

去重：同航線同出發日 24 小時內不重發；同航線任何出發日 24 小時內不重發；除非價格再降 ≥ 5%。

## 里程整合（BK 方法）

通知末段會附上：

```
💺 商務艙：現金 vs 里程
· 上海：商務現金 NT$16,968｜Asia Miles（國泰經 HKG） 25,000 點+稅 NT$2,500 → 每點 NT$0.58（成本 0.40）→ 考慮里程
```

每點價值 > 取得成本 → 用里程划算；反之用現金。原則：**先查到里程機位，再轉點／買點。**
有 `SEATS_AERO_API_KEY` 時，scan 會自動對輪詢中的 2 條航線查商務艙里程機位，低價通知裡一併附上最低哩數機位（Pro、個人用途）。沒有 key 就整段跳過。

## 測試

```bash
pytest -q
```

## 已知限制

- `fast-flights` 為非官方解析，Google 改版可能失效；失效時只剩 SerpApi 廣掃（每國每天一次）。
- SerpApi 免費 250 次/月，用盡自動停用，`quota` 指令可查。
- LINE 免費方案 200 則/月；程式在 190 則時停止推播。
- 富國島直飛班次少，多數日期無結果屬正常。
