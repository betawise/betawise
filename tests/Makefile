# Standalone experiment outputs are not normal applet build dependencies.
GENERATED_DIRS = .evidence qemu/build fonts/build rtl-size/build \
	link-cache-bench/build rtl-corpus/execution-build real-builds/build real-builds/build-interpreters \
	real-builds/cache real-builds/cache-interpreters ../.relative-calls

.PHONY: clean clean-research
clean:
	$(RM) -r -- $(GENERATED_DIRS)

# Stay out of repository metadata and vendored source trees.
clean-research:
	find ../research -type d \( -name .git -o -name upstream \) -prune -o \
		-type d -name build -prune -exec $(RM) -r -- {} +
