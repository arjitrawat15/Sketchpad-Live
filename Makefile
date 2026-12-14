.PHONY: build-web build-backend build-ai build run run-web run-backend run-ai stop clean help start

help:
	@echo "Available commands:"
	@echo "  make start          - Build images and start all services"
	@echo "  make build          - Build frontend, backend, and AI service images"
	@echo "  make build-web      - Build frontend image only"
	@echo "  make build-backend  - Build backend image only"
	@echo "  make build-ai       - Build AI service image only"
	@echo "  make run            - Run database, frontend, backend, and AI service containers"
	@echo "  make stop           - Stop and remove all containers"
	@echo "  make clean          - Remove containers, images, and network"
	@echo "  make help           - Show all available commands"

build:
	@echo "Building all service images..."
	docker compose build

start: build run

build-web:
	@echo "Building frontend image..."
	docker compose build web

build-backend:
	@echo "Building backend image..."
	docker compose build ws

build-ai:
	@echo "Building AI service image..."
	docker compose build ai-service

run:
	@echo "Starting database..."
	@docker compose up -d database
	@echo "Waiting for database to be ready..."
	@sleep 5
	@echo "Running database migrations..."
	@docker compose run --rm --no-deps web pnpm --filter @repo/prisma db:push
	@echo "Starting all services..."
	@docker compose up -d
	@echo "All services started!"
	@echo "Frontend:   http://localhost:3000"
	@echo "WebSocket:  ws://localhost:8080"
	@echo "AI Service: http://localhost:8000"

run-web:
	@docker compose up -d web

run-backend:
	@docker compose up -d ws

run-ai:
	@docker compose up -d ai-service

stop:
	@echo "Stopping containers..."
	@docker compose down

clean:
	@echo "Stopping containers and removing built images..."
	@docker compose down --rmi local
