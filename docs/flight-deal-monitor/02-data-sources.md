# 資料來源與通知管道評估（2026-09）

決策前提（使用者選擇）：零月費優先、TPE 出發、GitHub Actions 排程、程式碼放獨立 repo。

## 1. 現金票價來源

| 來源 | 費用 | 優點 | 風險／限制 | 決定 |
|---|---|---|---|---|
| SerpApi `google_flights` | 免費 250 次/月；付費 US$75/月起 | 結構化 JSON；含 `price_insights`（`lowest_price`、`price_level` low/typical/high、`typical_price_range`、`price_history`）＝ Google 自己的 benchmark | 配額少；每條航線每組日期 1 次 | **主要精查來源** |
| SerpApi `google_travel_explore` | 同一配額 | **一次呼叫回傳單一出發地的多目的地最低價**（含日期、天數） | 只給最低價，無明細 | **主要廣掃來源**（1 次覆蓋 10 城） |
| `fast-flights`（AWeirdDev/flights，PyPI `fast-flights` 3.1.0） | 免費、無配額 | 解析 Google Flights protobuf，1.9k stars；**2026-09-08 實測 TPE 出發 16 條航線 × 3 日期，40/48 次成功，全程 22 秒** | 非官方；Google 改格式就壞；可能被擋 | **每條航線多日期取樣的主力**（免費），SerpApi 留給廣掃與 `price_insights` 基準確認；SerpApi 配額用盡時也由它全權接手 |
| Amadeus Self-Service | 測試環境免費 | 官方 GDS | 測試環境為快取假資料；正式環境按量付費 | 不採用 |
| Kiwi Tequila／Skyscanner／Travelpayouts | 需申請或聯盟 | — | 審核、非個人用途 | 不採用 |
| 自寫 Playwright 爬 Google Flights | 免費 | 完全掌控 | 反爬、維護成本高、GitHub Actions IP 易被擋 | 不採用 |

## 2. 里程機位來源

| 來源 | 費用 | 說明 | 決定 |
|---|---|---|---|
| seats.aero Partner API | Pro US$9.99/月；1,000 次/日；非商業 | 24 個計畫（Alaska、AA、Aeroplan、Finnair、Qatar、Virgin、SQ、UA…）；Cached Search／Bulk Availability／Get Routes；國泰 Asia Miles 走獨立 Cathay Award Finder（180 天）；Live Search 僅商業夥伴 | **選配 adapter**，有 `SEATS_AERO_API_KEY` 才啟用 |
| 各航司官網 | 免費 | 需登入、反爬 | 不採用 |
| point.me／AwardTool／roame | 付費 | 無公開 API 或需商業合約 | 不採用 |

沒有 seats.aero 時，工具仍能做「里程價值計算」（BK 方法第 6 節），只是無法確認機位。

## 3. 通知管道

| 管道 | 狀態 | 決定 |
|---|---|---|
| LINE Notify | **2025-03-31 已終止** | 不可用 |
| LINE 官方帳號 Messaging API `POST https://api.line.me/v2/bot/message/push` | 免費「輕用量／Communication」方案每月 200 則（以收件人數計；Reply 不計）；超額直接回錯不寄 | **採用** |
| Telegram／Discord／ntfy | 免費無上限 | 使用者指定 LINE 官方帳號；可作為日後備援 | 暫不做 |

### LINE 配額設計

- 每次執行只推**一則**彙整訊息（Flex Message carousel 或純文字），有異常才推。
- 排程每 6 小時 → 最多 4 則/日 → 120 則/月 < 200。
- 執行前呼叫 `GET /v2/bot/message/quota/consumption` 檢查已用量，≥190 則時降為只記錄不推播。

## 4. SerpApi 免費配額（250 次/月）分配

| 用途 | 每次執行 | 每日（4 次執行） | 每月 |
|---|---|---|---|
| `google_travel_explore` TPE 廣掃 | 1 | 4 | 120 |
| `google_flights` 精查（explore 發現疑似低價 + 輪詢 1 條航線） | 0–2 | ≤4 | ≤120 |
| 保留 | — | — | 10 |

工具內建每月用量計數（存於 `data/state.json`），達 240 時所有 SerpApi 呼叫自動改走 `fast-flights`。

## 5. 目的地機場代碼

| 城市 | 機場 | 備註 |
|---|---|---|
| 上海 | PVG、SHA | SHA 對 TSA 松山（設定為 TPE-PVG、TSA-SHA 兩條） |
| 北京 | PEK | 大興 PKX 無台灣航線（實測 Google Flights 無結果） |
| 曼谷 | BKK、DMK | DMK 多為廉航 |
| 胡志明 | SGN | |
| 河內 | HAN | |
| 峴港 | DAD | |
| 富國島 | PQC | 直飛班次少，多經 SGN |
| 東京 | NRT、HND | HND 對 TSA 松山（設定為 TPE-NRT、TPE-HND、TSA-HND 三條） |
| 大阪 | KIX | |
| 福岡 | FUK | |

出發：TPE（桃園）為主，TSA（松山）僅對 SHA／HND。
