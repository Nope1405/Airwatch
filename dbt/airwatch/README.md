# dbt project `airwatch`

Kho dữ liệu `airwatch_dwh` (PostgreSQL). Nguồn là schema `raw` do `pipelines/load.py` nạp.

```
raw.air_quality_hourly, raw.weather_hourly      (load.py, decisions.md D15)
  └─ staging      stg_*            view: đổi tên cột, giờ Việt Nam, test chất lượng
      └─ intermediate int_*        view: ghép không khí + thời tiết
          └─ marts  dim_*, fct_*, mart_*   table (fct_* incremental)
seeds: locations.csv (34 tỉnh, dùng chung với pipeline), aqi_categories.csv (US EPA + lời khuyên)
```

Chạy (từ gốc repo, script tự nạp `.env`):

```powershell
.\scripts\dbt.ps1 build                 # seed + run + test
.\scripts\dbt.ps1 source freshness      # dữ liệu mới nhất không cũ hơn 2 giờ
.\scripts\dbt.ps1 docs generate; .\scripts\dbt.ps1 docs serve   # lineage
```

Pipeline hằng giờ (`pipelines/run.py`) tự chạy `dbt build` sau bước load.
