.PHONY: install setup test coverage lint start stop status clean help \
        e2e-up e2e-down e2e-test e2e-logs e2e-reset e2e-shell \
        e2e-dump e2e-probe e2e-probe-mm

RUNTIME_DIR := $(HOME)/.agentcoop
CONFIG      := $(RUNTIME_DIR)/config.yaml

help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage:\n  make \033[36m<target>\033[0m\n\nTargets:\n"} \
	     /^[a-zA-Z0-9_-]+:.*?##/ { printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

install: ## Install dependencies (uv sync)
	uv sync

test: ## Run test suite
	uv run pytest tests/ -v --tb=short

coverage: ## Run the test suite with branch coverage and print the gaps
	uv run pytest tests/unit tests/coop tests/roomsim -q --timeout=120 \
		--cov=coop --cov-branch --cov-report=term-missing:skip-covered

lint: ## Run ruff check (if installed)
	@if command -v ruff >/dev/null 2>&1; then \
	    ruff check coop/ tests/ tools/ adapters/; \
	elif uv run ruff --version >/dev/null 2>&1; then \
	    uv run ruff check coop/ tests/ tools/ adapters/; \
	else \
	    echo "ruff not installed — skipping lint"; \
	fi

start: ## Start daemon
	uv run coop start

stop: ## Stop daemon
	uv run coop stop

status: ## Show daemon status
	uv run coop status

clean: ## Remove __pycache__, .coverage, dist/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name '*.pyc' -delete 2>/dev/null || true
	rm -f .coverage coverage.json .coverage.*
	rm -rf dist/ build/ *.egg-info

# =============================================================================
# E2E Test Targets
# Requires: Docker. The daemon under test runs in the pytest process; Docker holds
# only the Rocket.Chat and Mattermost servers it talks to.
# =============================================================================

E2E_COMPOSE := tests/e2e/docker-compose.yml
E2E_RC_URL  := http://localhost:3100
E2E_MM_URL  := http://localhost:8065

# Both platforms must be bootstrapped before the tests run: `depends_on:
# service_healthy` orders containers, and says nothing about whether the bot ACCOUNT
# exists yet.
e2e-up: ## Start Rocket.Chat + Mattermost for the E2E tests (idempotent)
	@echo "==> Starting MongoDB + Rocket.Chat ..."
	docker compose -f $(E2E_COMPOSE) up -d mongodb rocketchat
	@echo "==> Starting Postgres + Mattermost ..."
	docker compose -f $(E2E_COMPOSE) up -d postgres mattermost
	@echo "==> Running RC setup (creating RC accounts) ..."
	uv run python tests/e2e/setup.py --rc-url $(E2E_RC_URL)
	@echo "==> Running MM setup (creating MM team + accounts) ..."
	uv run python tests/e2e/mm_setup.py --mm-url $(E2E_MM_URL)
	@echo "==> Done. Run 'make e2e-test' to execute the test suite."

e2e-test: ## Run the E2E tests (requires e2e-up first)
	uv run pytest tests/e2e/ -v -s --timeout=180

e2e-logs: ## Tail logs for all E2E containers
	docker compose -f $(E2E_COMPOSE) logs -f

e2e-shell: ## Shell into a running E2E container (S=rocketchat|mongodb|mattermost|postgres)
	@test -n "$(S)" || (echo "usage: make e2e-shell S=rocketchat" && exit 1)
	docker compose -f $(E2E_COMPOSE) exec $(S) bash

e2e-dump: ## Write full container logs to ./e2e-logs (same set CI uploads)
	@mkdir -p e2e-logs
	@for c in acg-e2e-rocketchat acg-e2e-mongodb \
	          acg-e2e-mattermost acg-e2e-postgres; do \
	    docker logs $$c > e2e-logs/$$c.log 2>&1 || true; \
	done
	@docker compose -f $(E2E_COMPOSE) ps > e2e-logs/ps.txt 2>&1 || true
	@docker compose -f $(E2E_COMPOSE) config > e2e-logs/resolved-compose.yml 2>&1 || true
	@echo "==> Wrote e2e-logs/ ($$(ls e2e-logs | wc -l | tr -d ' ') files)"

e2e-probe: ## Re-verify the RC platform behaviour design §6 depends on, against the running stack
	uv run python scripts/probe_a1_rc.py \
	    --url $(E2E_RC_URL) \
	    --probe-user test_user --probe-password test_user_e2e_2024 \
	    --admin-user admin --admin-password admin_e2e_2024 \
	    --member-room acg-e2e-claude --outside-room acg-e2e-outside

# The probe answers a different question from the E2E test, which is why both
# exist: this one asks what MATTERMOST does (no AgentCoop involved), and is what to
# reach for when a version bump makes the pin guard fail. The E2E test asks
# whether AgentCoop honours it. A probe pass with an E2E failure means the runtime
# regressed; both failing means the platform changed under us.
#
# NOTE: this drives the acg_bot ACCOUNT — the same one the connector uses —
# and its membership isolation case JOINS the bot to the outside channel and
# removes it again. If it is killed partway the bot is left inside the outside
# channel; `mm_setup.py` removes it on the next `make e2e-up`.
e2e-probe-mm: ## Re-verify the Mattermost platform behaviour §6.2/§6.3 of docs/design/platform-behaviour.md depends on
	uv run python scripts/probe_a2_mm.py \
	    --url $(E2E_MM_URL) --team acg-e2e \
	    --probe-user acg_bot --probe-password acg_bot_e2e_2024 \
	    --admin-user mmadmin --admin-password mmadmin_e2e_2024 \
	    --member-channel acg-e2e-mm-claude --outside-channel acg-e2e-mm-outside

e2e-down: ## Stop and remove all E2E containers and volumes
	docker compose -f $(E2E_COMPOSE) down -v

e2e-reset: e2e-down e2e-up ## Full reset: tear down, recreate, re-setup
