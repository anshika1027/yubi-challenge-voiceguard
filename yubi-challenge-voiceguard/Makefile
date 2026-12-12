PY ?= python3
export PYTHONPATH := src

.PHONY: run test bench demo clean docker

# One command: build sample data, audit it, score it, benchmark it (about 1 minute on 2 cores).
run:
	@mkdir -p out reports
	$(PY) -m voiceguard demo
	$(PY) -m voiceguard generate --n 20000 --seed 1 --pool dev     --out out/dev.jsonl     --labels out/dev.labels.json
	$(PY) -m voiceguard generate --n 20000 --seed 2 --pool heldout --out out/heldout.jsonl --labels out/heldout.labels.json
	$(PY) -m voiceguard evaluate out/dev.jsonl     --labels out/dev.labels.json     --workers 2 --report reports/dev_report.json
	$(PY) -m voiceguard evaluate out/heldout.jsonl  --labels out/heldout.labels.json --workers 2 --benchmark --report reports/heldout_report.json
	$(PY) -m voiceguard audit out/heldout.jsonl --out out/heldout.verdicts.jsonl --workers 2
	$(PY) -m pytest -q -p no:cacheprovider tests/test_rules.py

test:
	$(PY) -m pytest -q -p no:cacheprovider tests

# Full 100,000-call day (about 2 minutes)
bench:
	@mkdir -p out reports
	$(PY) -m voiceguard generate --n 100000 --seed 77 --pool heldout --out out/day.jsonl --labels out/day.labels.json
	$(PY) -m voiceguard evaluate out/day.jsonl --labels out/day.labels.json --workers 2 --benchmark --report reports/day_report.json

demo:
	$(PY) -m voiceguard demo

docker:
	docker build -t voiceguard . && docker run --rm voiceguard

clean:
	rm -rf out .pytest_cache **/__pycache__
