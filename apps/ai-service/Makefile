.PHONY: test eval lint

test:
	python -m pytest tests/ -v

eval:
	python -m evals.run_all

lint:
	python -m ruff check app/ tests/ evals/ --select E,F,W
