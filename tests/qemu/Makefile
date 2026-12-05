include ../../toolchain/config.mk
.DEFAULT_GOAL := check
.PHONY: check clean
check:
	python3 setjmp.py
	python3 applet-flags.py
	python3 errno.py
	python3 abi.py
clean:
	$(RM) -r build
