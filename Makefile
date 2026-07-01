.PHONY: run-sim web tree

run-sim:
	PYTHONPATH=src/app python -m rat_monitor.daemon --simulate

web:
	cd src/web && python -m http.server 8000

tree:
	find . -maxdepth 4 -type f | sort

