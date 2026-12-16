.PHONY: help setup env build start start-rag start-inference start-llmops status logs stop update seed-demo init-db init-vector-db init-graph-db download-data download-model check demo test lint format

COMPOSE = docker compose
ALL = $(COMPOSE) --profile '*'
TOOLS = $(COMPOSE) run --rm --build --no-deps tools python -m scripts.manage
PYTHON ?= python3
QUALITY_VENV = .local/quality-venv
QUALITY_PYTHON = $(QUALITY_VENV)/bin/python

# Les outils écrivent les fichiers locaux avec l’identité de l’utilisateur Linux/macOS.
export LOCAL_UID := $(shell id -u)
export LOCAL_GID := $(shell id -g)

help:
	@echo "make setup        Configure, construit et lance le socle avec les alertes de démo"
	@echo "make start        Lance PostgreSQL, FastAPI et React"
	@echo "make start-rag    Lance ChromaDB et Neo4j"
	@echo "make init-db      Charge les exemples PostgreSQL, ChromaDB et Neo4j"
	@echo "make start-llmops Lance MLflow"
	@echo "make download-model / start-inference  Prépare et lance le SLM CPU"
	@echo "make download-data  Prépare l’archive GUIDE configurée dans .env"
	@echo "make check / status / logs / stop / update / demo"
	@echo "make test / lint / format  Vérifie ou formate Python sans conteneur"

env:
	@test -f .env || cp .env.example .env
	@mkdir -p .local/data .local/models

setup: env
	$(MAKE) seed-demo
	$(MAKE) start
	$(MAKE) check

build: env
	$(COMPOSE) build backend frontend

start: env
	$(COMPOSE) up -d --build --wait --wait-timeout 120 postgres backend frontend

start-rag: env
	$(COMPOSE) --profile rag up -d --wait --wait-timeout 180 chromadb neo4j

start-inference: env
	@test -s .local/models/model.gguf || { echo "Modèle absent. Lancer make download-model."; exit 1; }
	$(COMPOSE) --profile inference up -d --force-recreate --wait --wait-timeout 300 inference

start-llmops: env
	$(COMPOSE) --profile llmops up -d --wait --wait-timeout 120 mlflow

download-data: env
	$(TOOLS) download-data

download-model: env
	$(TOOLS) download-model

seed-demo: env
	$(COMPOSE) up -d --wait --wait-timeout 90 postgres
	$(TOOLS) seed-demo

init-vector-db: env
	$(COMPOSE) --profile rag up -d --wait --wait-timeout 120 chromadb
	$(TOOLS) init-vector-db

init-graph-db: env
	$(COMPOSE) --profile rag up -d --wait --wait-timeout 180 neo4j
	$(TOOLS) init-graph-db

init-db: seed-demo init-vector-db init-graph-db

check: env
	$(COMPOSE) exec -T backend python -c "from urllib.request import urlopen; print(urlopen('http://127.0.0.1:8000/ready', timeout=5).read().decode()); print('Frontend et proxy HTTP', urlopen('http://frontend:8080/api/alerts', timeout=5).status)"

status:
	$(ALL) ps

logs:
	$(ALL) logs --tail=100 --follow

stop:
	$(ALL) down

update:
	$(MAKE) start

demo: setup

$(QUALITY_VENV)/.installed: backend/requirements.txt backend/requirements-dev.txt
	$(PYTHON) -m venv $(QUALITY_VENV)
	$(QUALITY_PYTHON) -m pip install -r backend/requirements-dev.txt
	@touch $@

test: $(QUALITY_VENV)/.installed
	$(QUALITY_PYTHON) -m pytest

lint: $(QUALITY_VENV)/.installed
	$(QUALITY_PYTHON) -m ruff check backend scripts
	$(QUALITY_PYTHON) -m ruff format --check backend scripts

format: $(QUALITY_VENV)/.installed
	$(QUALITY_PYTHON) -m ruff format backend scripts
