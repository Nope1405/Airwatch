# AirWatch VN: lệnh Docker hằng ngày (GĐ 4). Cần Docker Compose v2.24+ và make.
# Windows không có make: dùng Git Bash (`make` qua choco/scoop) hoặc gõ thẳng lệnh docker compose
# tương ứng bên dưới. Chi tiết: docker/README.md
#
#   make up                         dựng toàn bộ hệ thống (build image nếu cần)
#   make down                       dừng, giữ dữ liệu
#   make test                       chạy bộ test trong Docker
#   make backfill START=2026-12-01 END=2026-12-07 [DATASET=air_quality]

COMPOSE ?= docker compose
DATASET ?= air_quality
START   ?=
END     ?=

# Bật bot khi .env đã có TELEGRAM_BOT_TOKEN
BOT_PROFILE := $(shell grep -Eqs '^TELEGRAM_BOT_TOKEN=.+' .env && echo --profile bot)

.DEFAULT_GOAL := help
.PHONY: help up down restart build ps logs test lint hourly backfill migrate psql bi destroy

help: ## Liệt kê lệnh
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

up: ## Dựng toàn bộ hệ thống (postgres, lake, API, dashboard, Airflow; bot nếu có token)
	$(COMPOSE) $(BOT_PROFILE) up -d --build
	@echo ""
	@echo "  API        http://localhost:8000/docs"
	@echo "  Dashboard  http://localhost:8501"
	@echo "  Airflow    http://localhost:8080   (tài khoản mặc định admin / admin)"
	@echo "  Lake       http://localhost:9001   (console object storage)"

down: ## Dừng hệ thống, giữ dữ liệu (volume)
	$(COMPOSE) --profile bot --profile bi down

restart: down up ## Dừng rồi dựng lại

build: ## Build lại image
	$(COMPOSE) build

ps: ## Trạng thái các service
	$(COMPOSE) ps -a

logs: ## Xem log (make logs S=api để xem một service)
	$(COMPOSE) logs -f --tail=200 $(S)

test: ## Chạy pytest trong Docker (database airwatch_test)
	$(COMPOSE) --profile test run --rm --build test

lint: ## Ruff trong Docker
	$(COMPOSE) --profile test run --rm --build test ruff check .

hourly: ## Chạy ngay DAG airwatch_hourly một lần (không chờ lịch)
	$(COMPOSE) exec airflow-scheduler airflow dags trigger airwatch_hourly

backfill: ## Nạp lại lịch sử: make backfill START=YYYY-MM-DD END=YYYY-MM-DD [DATASET=weather]
	@test -n "$(START)" -a -n "$(END)" || { echo "Cần START và END, ví dụ: make backfill START=2026-12-01 END=2026-12-07"; exit 1; }
	$(COMPOSE) run --rm init python -m pipelines.backfill --dataset $(DATASET) --start $(START) --end $(END)

migrate: ## Áp migration database ứng dụng (alembic upgrade head)
	$(COMPOSE) run --rm init alembic upgrade head

psql: ## Mở psql vào kho dữ liệu
	$(COMPOSE) exec postgres psql -U $${POSTGRES_USER:-airwatch} -d airwatch_dwh

bi: ## Bật thêm Metabase (http://localhost:3000)
	$(COMPOSE) --profile bi up -d metabase

destroy: ## XOÁ toàn bộ container và dữ liệu (volume): hỏi lại trước khi xoá
	@read -p "Xoá toàn bộ dữ liệu PostgreSQL, lake và log Airflow? Gõ 'xoa' để xác nhận: " ans; \
	  [ "$$ans" = "xoa" ] && $(COMPOSE) --profile bot --profile bi --profile test down -v || echo "Đã huỷ"
