PY ?= python3
VENV ?= .venv-kit
BIN = $(VENV)/bin

.PHONY: setup test clean ch01 ch02 ch03 ch04 ch05 ch06 ch07 ch08 ch09 ch10 ch11 ch12 ch13 ch14 ch15 ch16 ch17 ch18 ch19 ch20 ch21 ch22 ch23 ch24 ch25 ch26 ch27 ch28 ch29 ch30 ch31 ch32 ch33 ch34 ch35 ch36 ch37 ch38 ch39 ch40 ch41 ch42 ch43 ch44 ch45 ch46 ch47 ch48 ch49 ch50 ch51 ch52 ch53 ch54 ch55 ch56 ch57 ch58

setup:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -r requirements.txt
	$(BIN)/pip install -e ".[dev]"

test:
	$(BIN)/python -m pytest

ch01:
	$(BIN)/python -m haldenkit ch01 --workdir data

ch02:
	$(BIN)/python -m haldenkit ch02 --workdir data

ch03:
	$(BIN)/python -m haldenkit ch03 --workdir data

ch04:
	$(BIN)/python -m haldenkit ch04 --workdir data

ch05:
	$(BIN)/python -m haldenkit ch05 --workdir data

ch06:
	$(BIN)/python -m haldenkit ch06 --workdir data

ch07:
	$(BIN)/python -m haldenkit ch07 --workdir data

ch08:
	$(BIN)/python -m haldenkit ch08 --workdir data

ch09:
	$(BIN)/python -m haldenkit ch09 --workdir data

ch10:
	$(BIN)/python -m haldenkit ch10 --workdir data

ch11:
	$(BIN)/python -m haldenkit ch11 --workdir data

ch12:
	$(BIN)/python -m haldenkit ch12 --workdir data

ch13:
	$(BIN)/python -m haldenkit ch13 --workdir data

ch14:
	$(BIN)/python -m haldenkit ch14 --workdir data

ch15:
	$(BIN)/python -m haldenkit ch15 --workdir data

ch16:
	$(BIN)/python -m haldenkit ch16 --workdir data

ch17:
	$(BIN)/python -m haldenkit ch17 --workdir data

ch18:
	$(BIN)/python -m haldenkit ch18 --workdir data

ch19:
	$(BIN)/python -m haldenkit ch19 --workdir data

ch20:
	$(BIN)/python -m haldenkit ch20 --workdir data

ch21:
	$(BIN)/python -m haldenkit ch21 --workdir data

ch22:
	$(BIN)/python -m haldenkit ch22 --workdir data

ch23:
	$(BIN)/python -m haldenkit ch23 --workdir data

ch24:
	$(BIN)/python -m haldenkit ch24 --workdir data

ch25:
	$(BIN)/python -m haldenkit ch25 --workdir data

ch26:
	$(BIN)/python -m haldenkit ch26 --workdir data

ch27:
	$(BIN)/python -m haldenkit ch27 --workdir data

ch28:
	$(BIN)/python -m haldenkit ch28 --workdir data

ch29:
	$(BIN)/python -m haldenkit ch29 --workdir data

ch30:
	$(BIN)/python -m haldenkit ch30 --workdir data

ch31:
	$(BIN)/python -m haldenkit ch31 --workdir data

ch32:
	$(BIN)/python -m haldenkit ch32 --workdir data

ch33:
	$(BIN)/python -m haldenkit ch33 --workdir data

ch34:
	$(BIN)/python -m haldenkit ch34 --workdir data

ch35:
	$(BIN)/python -m haldenkit ch35 --workdir data

ch36:
	$(BIN)/python -m haldenkit ch36 --workdir data

ch37:
	$(BIN)/python -m haldenkit ch37 --workdir data

ch38:
	$(BIN)/python -m haldenkit ch38 --workdir data

ch39:
	$(BIN)/python -m haldenkit ch39 --workdir data

ch40:
	$(BIN)/python -m haldenkit ch40 --workdir data

ch41:
	$(BIN)/python -m haldenkit ch41 --workdir data

ch42:
	$(BIN)/python -m haldenkit ch42 --workdir data

ch43:
	$(BIN)/python -m haldenkit ch43 --workdir data

ch44:
	$(BIN)/python -m haldenkit ch44 --workdir data

ch45:
	$(BIN)/python -m haldenkit ch45 --workdir data

ch46:
	$(BIN)/python -m haldenkit ch46 --workdir data

ch47:
	$(BIN)/python -m haldenkit ch47 --workdir data

ch48:
	$(BIN)/python -m haldenkit ch48 --workdir data

ch49:
	$(BIN)/python -m haldenkit ch49 --workdir data

ch50:
	$(BIN)/python -m haldenkit ch50 --workdir data

ch51:
	$(BIN)/python -m haldenkit ch51 --workdir data

ch52:
	$(BIN)/python -m haldenkit ch52 --workdir data

ch53:
	$(BIN)/python -m haldenkit ch53 --workdir data

ch54:
	$(BIN)/python -m haldenkit ch54 --workdir data

ch55:
	$(BIN)/python -m haldenkit ch55 --workdir data

ch56:
	$(BIN)/python -m haldenkit ch56 --workdir data

clean:
	rm -rf data/*.sqlite data/*.csv data/*.md data/*.yml data/*.yaml .pytest_cache

ch57:
	$(BIN)/python -m haldenkit ch57 --workdir data

ch58:
	$(BIN)/python -m haldenkit ch58 --workdir data

ch59:
	$(BIN)/python -m haldenkit ch59 --workdir data
