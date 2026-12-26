# 來源、授權與重現

本版增補所依據的基礎資料取自 [v0.12.0](https://github.com/poplolioi11/tw-public-library-statistics/tree/v0.12.0)，commit d82ccff6b7f1c7ef9d55648d33ff61298092c3d8。基礎版本引用為曲宸宇（Chu, Chen-Yu），《臺灣公共圖書館跨年度統計》，[10.5281/zenodo.24764741](https://doi.org/10.5281/zenodo.24764741)。[系列 DOI](https://doi.org/10.5281/zenodo.23788193) 指向公開版本。引用增補資料時請標示 v0.13.0、原提供機關、來源網址、版次及定位。引用固定版本時應依 Zenodo 該版頁面所列 DOI。

## 權利分層

- 自行撰寫的程式及說明按 LICENSE。舊版權利見 [原庫分層說明](https://github.com/poplolioi11/tw-public-library-statistics/blob/v0.12.0/LICENSE.md) 和 LICENSE-v0.12.0.md。舊版相對連結與 snapshot_distribution 欄位均以原庫為準。此說明包沒有收錄整個原庫和全部快照。
- 資料集 173129、173135、173509、159657、177249、164569、170986 及另存待核的 100401、168915 的官方目錄均列[政府資料開放授權條款第 1 版](https://data.gov.tw/license)。使用時請標示苗栗縣政府教育處、高雄市政府主計處、新竹市文化局、國立公共資訊圖書館或南投縣政府及對應來源。臺中表 42 採[主計處網站宣告](https://www.dbas.taichung.gov.tw/565967/post)，只取指定統計欄位。
- 南投縣政府文化局年報按[網站宣告](https://www.nthcc.gov.tw/A5_5/content/1231)標示來源。臺北市立圖書館依[網站宣告](https://tpml.gov.taipei/News_Content.aspx?n=53AB485CA15EE160&s=290A354EF0DEF97C&sms=3B8BBC4BD1C61E19)及各年刊管理資訊，只摘借閱統計事實，**引用保留各版年刊第 3 頁**。版權資訊所在 PDF 頁見 tables/taipei-editions.csv。未推論其他文章、圖片或授權例外的利用權。
- 國圖閱讀報告、國資圖年報、高雄文化統計年報僅整理統計事實，沒有主張各原件、編排、網頁或全文開放。基隆僅作教育部數值的出處核對。沒有隨包散布 PDF、原始 HTML 或有條件申請的資料。
- [國資圖 6425](https://data.gov.tw/dataset/6425) 的 2023 資源授權止於明列版本。其他年度、平台填報值與申請取得的內容不套用。

## 最短重建方式

在一個新目錄將 04_documentation.zip 解開到 docs/，讓 docs/code 和 docs/evidence 位於該目錄下。自 [Zenodo](https://zenodo.org/records/24764741/files/observations.csv.gz?download=1) 或原庫 data/combined 取 observations.csv.gz 並置於工作目錄。從[教育部](https://stats.moe.gov.tw/files/time/library.ods)取得 library.ods。先核 SHA-256，原件更新時需另作版本覆核。以下均從工作目錄執行，不覆寫舊版。

```sh
mkdir -p release previews
python docs/code/county.py
python docs/code/combine.py
cp docs/code/tabs.json tabs.json
node docs/code/book.mjs
python docs/code/verify_book.py
```

前兩步只需 Python 3.12、DuckDB 2.0.1 與標準函式庫，可從原基礎表及隨包增量重建 CSV、Parquet。Excel 使用 Node.js 和具備 @oai/artifact-tool 2.8.184 的環境，該套件非一般公開依賴。無套件時可直接使用 Excel 成品或讀取各頁 CSV。工作簿預覽和 inspect 診斷檔不列入四個附件。code/results.json 和 code/tabs.json 為工作簿凍結輸入。

## 原件與完整查核

1. evidence/inputs.json 記錄取用網址、檔案大小、時間與 SHA-256。原始輸入存於 raw/，檔名用清單鍵。彙整入口可能每日變動，應保留本版本檔案並逐檔比對雜湊。國資圖 102 年報使用既存完整典藏原檔，日期表示本輪核驗。101 和 103 年報取自網頁典藏，原始機關連結、取用網址分列。網頁典藏日期不是統計年。
2. 具備相同原件時，在 county.py 之後執行 python docs/code/extract.py，可再生增量、版本對照及地方節選。需 PyMuPDF 1.26.6、lxml 6.1.1 和 Poppler pdftotext。抽取後執行 combine.py。PDF 初步以座標抽值，逐列或逐值核對 Poppler 文字。這些是程式檢核，不是人工校讀。
3. 新增識別碼取來源版本與原文定位的 SHA-256 前 22 個十六進位字元，加 obs- 前綴。核對 83,816 個識別碼唯一。Parquet 重讀後按 ID 比對 120 欄，數值採精確定點數比對。舊版原值、旗標和定位照錄。不同環境較適合比欄位值，壓縮位元組或文件時間可能不同。
4. quality.py 依[原抽樣程式](https://github.com/poplolioi11/tw-public-library-statistics/blob/v0.12.0/scripts/prepare_manual_quality_sample.py)重建題號，使用[固定提交 JSONL](https://raw.githubusercontent.com/poplolioi11/tw-public-library-statistics/4c4e656d94598627c364a49beb967ec437dff037/data/combined/observations.jsonl.gz)作 raw/sample-old.gz。校驗解壓後雜湊，抽掃描件 60、文字 PDF 40、結構檔 20。reader-120.csv 對應新版定位，reader-supplement.csv 依識別碼雜湊排序每個新增來源取一筆。這些是空白校讀清單，未包含雙人裁決。
5. legacy.py 從 repo/data/combined 下三個 v0.12.0 .gz 原件附加同一批資料，輸出至 github/。檢查 SQLite 完整性和四種格式的識別碼集合。它是本版附加建置，未替換原專案完整發行、年份分檔、網站及清單管線。
6. 本版採獨立的資料發布包。舊版的網站、原庫主表與分年檔未一併更新。原庫的臺北 101 年刊註記反映舊版處理決定。本次依各年刊權利頁與原表定位只摘錄統計事實，保留印頁與出處。

SHA256SUMS.txt 列出本包內檔案的雜湊，檔案本身除外。release-files.csv 列前三個分析附件。四個附件的校驗碼另見 GitHub 發布檔 SHA256SUMS.txt。
