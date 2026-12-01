SUBDIRS = os3k tests/qemu fonts applets
CLEAN_SUBDIRS = os3k tests fonts applets

include Makefile.common

tests/qemu fonts applets: os3k
applets: fonts

.PHONY: clean-research
clean-research:
	+$(MAKE) -C tests clean-research
