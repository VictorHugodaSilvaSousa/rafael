# Atalhos opcionais; a fonte de verdade é scripts/tasks.py (funciona sem make no Windows).
PY ?= python

.PHONY: check test lint types bandit secrets audit lock

check test lint types bandit secrets audit lock:
	$(PY) scripts/tasks.py $@
