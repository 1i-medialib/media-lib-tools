init:
	pip install -r requirements.txt

test:
	py.test tests

run-api:
	uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload

.PHONY: init test run-api

