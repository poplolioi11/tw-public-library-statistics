# 臺灣公共圖書館跨年度統計 v0.13.0

**初次使用只需下載 [01_START.xlsx](01_START.xlsx)**。第一張表每列為原表一個縣市的一年。想直接交給 AI、R 或 Python 做縣市分析，下載 [02_county.csv](02_county.csv) 即可。兩者縣市資料完全相同。

- 2006–2025 年，455 個縣市年。按原表行政區，請留意 2011 年前後區劃變化。借閱人次包含重複到訪，圖書及席位為年底存量。
- [03_observations.parquet](03_observations.parquet) 收錄 83,816 筆、120 欄。完整來源紀錄按原版與統計母體分開。全表不可直接加總。
- [04_documentation.zip](04_documentation.zip) 收錄資料字典、出處、權利、查核表、增量及重建程式。詳見 [權利分層與引用](RIGHTS.md)。
- 本次新增 1,831 格，含 1,793 個數值、35 個短橫和 3 個空欄。新增苗栗、高雄、新竹市、南投、臺中、臺北及國圖、國資圖的指定表格。基隆十版教育文化章與教育部重疊，另附核對表。
- 新竹市 11510 有 143／144 格與前六個月合計相符。整期獨立列為待核，單月分析請排除 aggregation_role 為 quarantined_period 的紀錄。南投兩份年份未明的逐館資料只供核對。
- 程式比對已完成，人工抽樣核讀與獨立雙校尚未完成。各原機關資料分別適用其權利與署名條件。

## 完整資料的其他格式

[CSV.gz](observations.csv.gz) · [JSONL.gz](observations.jsonl.gz) · [SQLite.gz](library_statistics.sqlite.gz) 與 Parquet 的識別碼集合一致。請擇一使用。[校驗碼](SHA256SUMS.txt)

v0.13.0 採獨立的資料發布目錄。此標籤下的新版在 `releases/v0.13.0/`，原庫 `data/combined/`、分年檔及網站仍為 v0.12.0 基準。本版可由基準及文件包中的增量重新建立。

[Zenodo 系列](https://doi.org/10.5281/zenodo.23788193) · [基礎版本 v0.12.0](https://doi.org/10.5281/zenodo.24764741)
