.PHONY: format lint

# Rewrite Python, shell and Markdown files in place
format:
	@./scripts/quality.sh format

# Report format and lint problems without modifying files
lint:
	@./scripts/quality.sh lint
