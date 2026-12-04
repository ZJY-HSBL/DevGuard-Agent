.PHONY: install test doctor init db-migrate demo image api demo-integration

install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"

test:
	cd backend && .venv/bin/python -m pytest tests/ -q

doctor:
	cd backend && .venv/bin/devguard doctor

init:
	cd backend && .venv/bin/devguard init

db-migrate:
	cd backend && .venv/bin/alembic upgrade head

image:
	docker build -f docker/Dockerfile.test -t devguard-test-runtime:0.1.0 .

demo:
	cd backend && .venv/bin/devguard repo import ../examples/buggy_projects/calculator_repair --name calculator-repair

api:
	cd backend && .venv/bin/uvicorn app.main:app --port 8000

demo-integration: image
	cd backend && DEVGUARD_RUN_DOCKER_DEMO=1 .venv/bin/python -m pytest tests/test_demo_docker.py -q
