.PHONY: all test lint
all:                         # every number, the documents and the page: about 15 minutes, needs 811 MB of reports
	mizania fetch && mizania study --again && mizania docs && mizania page
test:
	pytest -q
lint:
	ruff check .
