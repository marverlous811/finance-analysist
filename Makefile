.PHONY: format lint

# Rewrite Python, shell and Markdown files in place
format:
	@./scripts/quality.sh format

# Report format and lint problems without modifying files
lint:
	@./scripts/quality.sh lint

.PHONY: fmt test e2e check-gates

fmt: format

test:
	@uv run --python 3.12 --locked pytest -q

e2e:
	@uv run --python 3.12 --locked pytest -q tests/test_mcp_worker.py

check-gates: test
	@docker compose --env-file .env.example config --quiet
