init:
	pip install -r requirements.txt

test:
	py.test tests

run-api:
	uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload

docker-build:
	docker compose build

docker-up:
	docker compose up -d

docker-down:
	docker compose down

docker-logs:
	docker compose logs -f

.PHONY: init test run-api docker-build docker-up docker-down docker-logs


