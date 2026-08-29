# 爸的火車助手（LINE）

給長輩用的台鐵訂票助手：只服務 **豐原 ⇄ 臺北**。  
在 LINE 裡選方向、日期、時段，列出自強／莒光班次，再跳到 **台鐵官方訂票頁** 完成付款。

這不是官方 App，也不會在聊天室刷卡或代填身分證。

## 你爸會看到的流程

1. 加好友 → 歡迎詞  
2. 點圖文選單 **北上** 或 **南下**  
3. 直接開日曆選出發日期（沒有今天／明天／後天；日曆預設停在約一個月後）  
4. 選早上／下午／晚上  
5. 看到班次卡片（票價以 **敬老票 2 張** 顯示），點 **訂這班**  
6. 打開台鐵官方畫面：請選敬老票、張數 2；付款後車票在「台鐵e訂通」

卡住就點 **找人幫忙**（會推播到你的 LINE）。

## 本機啟動

```bash
cd extras/dad-tra-line-bot
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# 編輯 .env，填入 LINE 與 TDX 金鑰
uvicorn app:app --reload --port 8000
```

健康檢查：<http://127.0.0.1:8000/health>

LINE Webhook 必須是 HTTPS。本機可用 ngrok 或 Cloudflare Tunnel：

```bash
ngrok http 8000
# Webhook URL 填 https://<ngrok網域>/callback
```

## LINE 設定

1. 到 [LINE Developers](https://developers.line.biz/) 建立 Provider 與 Messaging API Channel  
2. 帳號名稱建議：**爸的火車助手**（不要叫「台鐵」）  
3. 複製 Channel secret、Channel access token 到 `.env`  
4. Messaging API → Webhook URL：`https://你的網域/callback`，打開 Use webhook  
5. 官方帳號後台：**關掉自動回應訊息**  
6. 用自己的 LINE 加好友測試  
7. 傳 `我的編號` 取得 userId；把兒子的 userId 填進 `LINE_SON_USER_ID`  
8. 建立圖文選單：

```bash
python scripts/create_rich_menu.py
```

只產生圖片、稍後再上傳：

```bash
python scripts/create_rich_menu.py --image-only
```

## TDX 設定

1. 到 [TDX](https://tdx.transportdata.tw/register) 註冊並申請 API 金鑰  
2. 填入 `TDX_CLIENT_ID`、`TDX_CLIENT_SECRET`  
3. （選填）在會員中心申請 **臺鐵訂票導訂**；通過後把導訂 GET 端點填進 `TDX_TRA_DEEPLINK_URL`  
4. 沒有導訂權限時，會改開 [台鐵官方個人訂票頁](https://www.railway.gov.tw/tra-tip-web/tip/tip001/tip123/query)，並用文字列出出發站、抵達站、日期、車次

使用的官方端點：

| 用途 | 方法 |
|---|---|
| 認證 | `POST https://tdx.transportdata.tw/auth/realms/TDXConnect/protocol/openid-connect/token` |
| 班次 | `GET /v3/Rail/TRA/DailyTrainTimetable/OD/{起點}/to/{迄點}/{yyyy-MM-dd}` |
| 票價 | `GET /v3/Rail/TRA/ODFare/{起點}/to/{迄點}` |

車站代碼：豐原 `3230`、臺北 `1000`。

## 部署

任何能跑 Python 3.12、提供 HTTPS 的平台都可以，例如 Render：

1. 連這個 repo，Root Directory 設 `extras/dad-tra-line-bot`  
2. Build：`pip install -r requirements.txt`  
3. Start：`uvicorn app:app --host 0.0.0.0 --port $PORT`  
4. 環境變數貼上 `.env` 那些鍵（不要把 `.env` 提交上去）  
5. 把 LINE Webhook 改成 `https://你的服務網域/callback`  
6. 再跑一次 `python scripts/create_rich_menu.py`

## 測試

```bash
cd extras/dad-tra-line-bot
pytest -q
```

測試用假時刻表，不需要 LINE 或 TDX 金鑰。

## 注意

- 時刻表 **不等於** 還有位子；有沒有票以台鐵畫面為準  
- 不要把身分證、信用卡寫進這個機器人  
- 一個月內累積 6 次訂了沒付款，台鐵會停權  
- 連假熱門車次可能瞬間沒位，請提早訂或改點「找人幫忙」
