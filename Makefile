.PHONY: run-sim web tree test native

run-sim:
	PYTHONPATH=src/app python -m rat_monitor.daemon --simulate

web:
	cd src/web && python -m http.server 8000

tree:
	find . -maxdepth 4 -type f | sort

test:
	PYTHONPATH=src/app python -m unittest discover -s tests -v

native:
	./scripts/fetch_melexis_library.sh
	$(MAKE) -C src/native
