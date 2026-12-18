#!/bin/sh
# Khởi tạo một lần khi `make up` (service init). Chạy lại nhiều lần vẫn an toàn.
set -eu

echo "== Bucket lake"
for i in 1 2 3 4 5 6 7 8 9 10; do
  python -m pipelines.storage && break
  [ "$i" = 10 ] && { echo "Không kết nối được object storage"; exit 1; }
  echo "Object storage chưa sẵn sàng, thử lại sau 3 giây ($i/10)"; sleep 3
done

echo "== Migration database ứng dụng (alembic)"
alembic upgrade head

echo "== Bảng raw trong kho"
python -c "from pipelines.load import ensure_raw_tables, get_engine; ensure_raw_tables(get_engine())"

echo "== dbt build (seed, model, test)"
python -m pipelines.dbt_runner build

echo "Khởi tạo xong"
