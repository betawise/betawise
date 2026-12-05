SUBDIRS = os3k fonts applets
CLEAN_SUBDIRS = os3k tests fonts applets

include Makefile.common

fonts applets: os3k
applets: fonts

.PHONY: clean-research
clean-research:
	+$(MAKE) -C tests clean-research

.PHONY: toolchain check
toolchain:
	./toolchain/build.sh all

check: os3k
	CROSS_COMPILE="$(CROSS_COMPILE)" python3 tests/console/check-link.py
	bash tests/console/check.sh
	python3 tests/toolchain/check.py --prefix "$(CROSS_COMPILE)"
	python3 tests/toolchain/syscall-abi.py --prefix "$(CROSS_COMPILE)"
	python3 tests/toolchain/audit_runtime.py --prefix "$(CROSS_COMPILE)"
	$(MAKE) -C tests/qemu check
