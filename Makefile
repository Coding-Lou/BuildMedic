COMPOSE := docker compose
TOOLS   := $(COMPOSE) run --rm --build tools
CASE    ?= failing-test

.PHONY: help init up seed break fix eval test logs down clean

help:
	@echo "make up      build and start everything (creates .env on first run)"
	@echo "make seed    create depots/users, submit sample content, run first build"
	@echo "make break   submit a broken change: make break CASE=compile-error"
	@echo "make fix     restore the known-good game"
	@echo "make eval    run all broken cases and score the triage agent"
	@echo "make test    unit tests for the triage script"
	@echo "make down    stop (keeps data)    make clean  stop and DELETE all data"

init:
	./scripts/init-secrets.sh

up: init
	$(COMPOSE) up -d --build --wait

seed:
	$(TOOLS) bash tools/seed.sh

break:
	$(TOOLS) python tools/bm.py break $(CASE)

fix:
	$(TOOLS) python tools/bm.py fix

eval:
	$(TOOLS) python tools/bm.py eval $(CASES)

test: init
	$(COMPOSE) run --rm --build --no-deps tools pytest -q -p no:cacheprovider tests

logs:
	$(COMPOSE) logs -f --tail=100

down:
	$(COMPOSE) down

clean:
	$(COMPOSE) down -v
