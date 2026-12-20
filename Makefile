.PHONY: dev up down build smoke clean

dev:      ## 一键本地开发（自动装依赖）
	@bash start.sh

up:       ## 单容器上线（需 Docker）
	docker compose up -d --build

down:
	docker compose down

build:    ## 只构建前端产物
	cd frontend && npm run build

smoke:    ## 接口自检
	@bash scripts/smoke.sh

clean:
	rm -rf frontend/dist frontend/node_modules backend/__pycache__ backend/app/__pycache__ backend/app/adapters/__pycache__ .dev-logs
