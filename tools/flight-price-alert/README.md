# 機票價格提醒（只監控、只通知）

這個工具會依你設定的航線查**公開／快取票價**，達標時用 LINE 通知。通知裡附上 Google Flights 搜尋連結，**由你自己到官方頁面下單**。

這不是課程教材，也不會自動填單、自動付款、自動搶位或操作 Trip.com／航空公司結帳頁。

## 合法範圍

會做：

- 用 mock 資料或 [Travelpayouts / Aviasales Data API](https://support.travelpayouts.com/hc/en-us/articles/203956163-Aviasales-Data-API) 查價
- 價格低於 `max_price`，或相對上次快照下跌超過 `drop_percent` 時通知
- 用 [LINE Messaging API](https://developers.line.biz/en/docs/messaging-api/sending-messages/) 推播（LINE Notify 已停用）

不會做：

- 登入 OTA、繞過驗證碼／排隊／限流
- 自動下單或代你付款
- 爬 Trip.com 或其他網站 HTML

票價來源是合作方快取資料，不是即時秒殺庫存。最短輪詢間隔為 15 分鐘，設定值不可更短。

## 設定

1. 複製設定檔：

```bash
cd tools/flight-price-alert
cp routes.example.yaml routes.yaml
cp .env.example .env
```

2. 編輯 `routes.yaml`：航線 IATA、日期、`max_price`、幣別。實查時把 `provider` 改成 `travelpayouts`。
3. 到 [Travelpayouts](https://www.travelpayouts.com/) 申請 Data API token，寫入 `.env` 的 `TRAVELPAYOUTS_TOKEN`。
4. 在 [LINE Developers](https://developers.line.biz/) 建立 Messaging API 頻道，把官方帳號加為好友，填入：

- `LINE_CHANNEL_ACCESS_TOKEN`
- `LINE_USER_ID`

5. 安裝套件（課程虛擬環境已包含這些套件時可略過）：

```bash
pip install -r requirements.txt
```

## 使用

在 `tools/flight-price-alert` 目錄執行：

```bash
python -m flight_price_alert --dry-run
python -m flight_price_alert
```

- `--dry-run`：印出將送出的訊息，不推 LINE
- `--stdout`：正式查價但把通知印到終端
- `--force`：忽略最短輪詢間隔（仍不會下單）
- `--routes`：指定設定檔

本機排程範例（每 30 分鐘，密鑰只放你自己的環境）：

```cron
*/30 * * * * cd /path/to/ai-agents-for-beginners/tools/flight-price-alert && python -m flight_price_alert
```

不要把 LINE 或 Travelpayouts 密鑰寫進課程根目錄的 `.env.example`，也不要加到 GitHub Actions。

## 測試

```bash
cd tools/flight-price-alert
python -m unittest discover -s tests -v
```
