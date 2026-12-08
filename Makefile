SUBDIRS = os3k fonts applets
# The repository-wide cleaner covers applets, tests and research together.
CLEAN_SUBDIRS =

include Makefile.common

fonts applets: os3k
applets: fonts
applets: private export BETAWISE_FONTS_READY := 1

.PHONY: clean-research
clean-research:
	+$(MAKE) -C tests clean-research

.PHONY: toolchain check
toolchain:
	./toolchain/build.sh all

# Shared local/GitHub CI entry point; toolchain and submodules are prerequisites.
check: os3k
	CROSS_COMPILE="$(CROSS_COMPILE)" python3 tests/console/check-link.py
	bash tests/console/check.sh
	python3 tests/toolchain/check.py --prefix "$(CROSS_COMPILE)"
	python3 tests/toolchain/syscall-abi.py --prefix "$(CROSS_COMPILE)"
	python3 tests/toolchain/audit_runtime.py --prefix "$(CROSS_COMPILE)"
	$(MAKE) -C tests/qemu check
	python3 -m unittest discover -s tests/cleanup -p 'test_*.py'
	python3 tests/test-archived-sources.py
	python3 tests/check-doc-links.py
	python3 tests/check-applet-ids.py
	python3 tests/check-fortify.py
	python3 -m unittest discover -s tests/fonts -p 'test_*.py'
	python3 -m unittest discover -s tests/mame/asneo -p 'test_*.py'
	python3 tests/ui/check-small-list.py
	+$(MAKE) all
	CROSS_COMPILE="$(CROSS_COMPILE)" python3 tests/fonts/check_minimal_fonts.py
	python3 tests/toolchain/check-images.py
	+$(MAKE) -C applets/Fizmo check

# Private-ROM integration is separate from firmware-free GitHub CI.
.PHONY: check-emu check-all
check-emu:
	python3 tests/check-emulators.py $(EMU_ARGS)

check-all: check
	+$(MAKE) check-emu

.PHONY: clean-generated
clean: clean-generated
clean-generated:
	python3 tests/clean.py
