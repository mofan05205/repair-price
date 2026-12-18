# 手機維修比價

每天自動抓取保衛站（副廠／原廠）、Q哥、機刻救援、三星的維修報價，
整理成 docs/data.json，由 docs/index.html 提供搜尋比價。

## 設定步驟（約 5 分鐘）
1. 在 GitHub 建一個新的 repository（Public 或 Private 皆可，Pages 免費版需 Public）。
2. 把這個資料夾的所有檔案上傳（保留 .github/workflows 資料夾）。
3. 到 Settings → Actions → General → Workflow permissions，選「Read and write permissions」。
4. 到 Actions 分頁 → update-prices → Run workflow，手動跑第一次。
5. 到 Settings → Pages，Source 選「Deploy from a branch」，Branch 選 main，資料夾選 /docs。
6. 完成後網址是 https://你的帳號.github.io/repo名稱/ ，之後每天台灣時間 06:00 自動更新。

## 看哪裡確認有沒有成功
查詢頁最下方會列出每個來源的「筆數」與「更新時間」。
來源出現 ⚠ 代表那次抓取失敗（顯示的是舊資料），可到 Actions 的 log 看原因。

## 要新增或修改的地方
- 新增來源：scraper/scrape.py 的 SOURCES
- 零件名稱對照（例如把「背蓋」視為「背板」）：scraper/scrape.py 的 RULES
- 更新頻率：.github/workflows/update.yml 的 cron
