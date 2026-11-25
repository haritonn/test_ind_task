.PHONY: install account unit test contract-test demo demo-open demo-contract demo-contract-open live-smoke live-auth live-e2e lint report open verify

DEMO_SLOW_MO_MS ?= 180

install:
	uv sync --frozen
	uv run playwright install chromium
	npm ci

account:
	uv run python -m core.bootstrap

unit:
	uv run pytest --target=contract -m unit --alluredir=artifacts/unit-results --clean-alluredir

test: contract-test

contract-test:
	uv run pytest --target=contract --allow-orders --clean-alluredir

demo:
	@status=0; HEADLESS=false SLOW_MO_MS=$(DEMO_SLOW_MO_MS) uv run pytest baucenter_tests --alluredir=artifacts/baucenter-results --clean-alluredir || status=$$?; \
	  npm exec -- allure generate artifacts/baucenter-results --clean -o artifacts/baucenter-report || exit $$?; exit $$status

demo-open:
	npm exec -- allure open artifacts/baucenter-report

demo-contract:
	HEADLESS=false SLOW_MO_MS=$(DEMO_SLOW_MO_MS) uv run pytest --target=contract --allow-orders -m 'not unit' --alluredir=artifacts/demo-results --clean-alluredir
	npm exec -- allure generate artifacts/demo-results --clean -o artifacts/demo-report

demo-contract-open:
	npm exec -- allure open artifacts/demo-report

live-smoke:
	uv run pytest --target=live -m smoke --clean-alluredir

live-auth:
	uv run pytest --target=live -m auth --alluredir=artifacts/live-auth-results --clean-alluredir

live-e2e:
	uv run pytest --target=live -m e2e --allow-orders --alluredir=artifacts/live-e2e-results --clean-alluredir

lint:
	uv run ruff check .

report:
	npm run report

open:
	npm run report:open

verify: lint contract-test report
	uv run python -m core.verify_artifacts --target=contract
