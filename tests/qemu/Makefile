OBJ = build/test.o build/externs.o
TARGET = build/test.OS3KApp

include ../../Makefile.common

.PHONY: check
check:
	python3 test_build_tools.py
	python3 test_got_addends.py
	python3 test_memory_caches.py
	python3 test_link_cache.py
	python3 test_elf_snapshot.py
	python3 test_fast_paths.py
	python3 test_render_scans.py
	python3 test_full_search.py
	python3 test_chain_layout.py
	python3 test_layout_bookkeeping.py
	python3 test_linker_layout.py
	python3 test_pc_islands.py
	python3 test_archive_order.py
	python3 pc-islands.py
	python3 test_elf_reader.py
	python3 test_post_cleanup.py
	python3 post-cleanup.py
	python3 test_assembly_analysis.py
	python3 test_rtl_hints.py
	python3 test_rtl_extensions.py
	python3 ../rtl-corpus/test_semantics.py
	python3 ../rtl-corpus/test_executable.py
	python3 ../real-builds/test_backend.py
	python3 ../real-builds/test_preprocessor.py
	python3 ../real-builds/test_inputs.py
	python3 ../real-builds/test_acceptance_control.py
	python3 ../rtl-corpus/run.py
	python3 ../rtl-corpus/run.py --profile o2
	python3 operand-folding.py
	python3 ../check-applet-ids.py
	+CROSS_COMPILE="$(CROSS_COMPILE)" ./build.sh

	+CROSS_COMPILE="$(CROSS_COMPILE)" python3 abi-bridges.py

	+CROSS_COMPILE="$(CROSS_COMPILE)" python3 applet-flags.py

	+CROSS_COMPILE="$(CROSS_COMPILE)" python3 setjmp.py

	+CROSS_COMPILE="$(CROSS_COMPILE)" python3 relative-fixups.py

.PHONY: check-rtl-executable
check-rtl-executable:
	python3 ../rtl-corpus/test_semantics.py
	python3 ../rtl-corpus/test_executable.py
	python3 ../rtl-corpus/run.py
	python3 ../rtl-corpus/run.py --profile o2
	python3 ../rtl-corpus/executable.py

.PHONY: check-godbolt-real-builds
check-godbolt-real-builds:
	python3 ../real-builds/test_backend.py
	python3 ../real-builds/test_preprocessor.py
	python3 ../real-builds/test_inputs.py
	python3 ../real-builds/test_acceptance_control.py
	python3 ../real-builds/run.py

.PHONY: check-godbolt-interpreters
check-godbolt-interpreters:
	python3 ../real-builds/test_backend.py
	python3 ../real-builds/test_preprocessor.py
	python3 ../real-builds/test_inputs.py
	python3 ../real-builds/test_acceptance_control.py
	python3 ../real-builds/interpreters.py
