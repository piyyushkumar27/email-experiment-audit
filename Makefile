.PHONY: data analyze test all clean

all: data analyze test

data:
	python3 src/generate_data.py

analyze:
	python3 src/analyze.py

test:
	python3 -m unittest discover -s tests -v

clean:
	rm -rf outputs/tables outputs/figures outputs/decision.json src/__pycache__ tests/__pycache__
