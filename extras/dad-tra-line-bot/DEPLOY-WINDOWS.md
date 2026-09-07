# 雲端部署（Windows，電腦可關機）

目標：機器人 24 小時在雲端跑，**不必再開 ngrok、不必開著電腦**。  
請用**全新的 GitHub 專案**，不要推進原本的 AI Agents 課程 repo。

## 1. 把訂票程式單獨放到新的 GitHub

1. 瀏覽器登入 GitHub → 右上角 **+** → **New repository**
2. Repository name 填：`dad-tra-line-bot`
3. 選 **Private**（建議，裡面之後不要放金鑰）
4. **不要**勾選 Add README
5. 按 **Create repository**
6. 頁面上按 **uploading an existing file**
7. 打開桌面 `爸的火車助手`，把裡面的檔案**全部拖進去**（`app.py`、`bot`、`requirements.txt`、`render.yaml` 等）
8. **不要上傳** `.env`（金鑰不能上傳）
9. 按 **Commit changes**

## 2. 用 Render 上線

1. 打開 https://render.com/ 用 GitHub 帳號註冊／登入
2. **Dashboard → New → Web Service**
3. 連 GitHub，選剛才的 `dad-tra-line-bot`
4. 設定：
   - Name：`dad-tra-line-bot`
   - Region：選離台灣近的（例如 Singapore，若有）
   - Runtime：Python
   - Build Command：`pip install -r requirements.txt`
   - Start Command：`uvicorn app:app --host 0.0.0.0 --port $PORT`
5. 方案：
   - **免費**可能會睡覺，你爸第一次點可能卡住
   - 要隨時可用，選 **Starter**（會收費，但電腦可關）
6. **Environment** 把本機 `.env` 那些鍵貼上去（不要把 `.env` 檔本身上傳）：
   - `LINE_CHANNEL_SECRET`
   - `LINE_CHANNEL_ACCESS_TOKEN`
   - `LINE_SON_USER_ID`
   - `TDX_CLIENT_ID`
   - `TDX_CLIENT_SECRET`
   - `LINE_SKIP_SIGNATURE` = `false`
7. 按 **Deploy**
8. 等出現綠色 Live，複製網址，例如 `https://dad-tra-line-bot.onrender.com`
9. 瀏覽器打開 `https://你的網址/health`，應看到 `ok`

## 3. 改 LINE Webhook（之後不用 ngrok）

LINE Developers → Messaging API → Webhook URL 改成：

```
https://你的網址/callback
```

打開 Use webhook，按 Verify。  
本機的 ngrok 視窗可以關，電腦也可以關。

## 4. 圖文選單（做一次即可）

若四格按鈕已經有了，這步可跳過。還沒有的話，電腦開一次命令提示字元：

```bat
cd %USERPROFILE%\Desktop\爸的火車助手
.venv\Scripts\activate
python scripts\create_rich_menu.py
```

這只是跟 LINE 說「請顯示四格按鈕」，跟伺服器在哪裡無關。
