# Shared compiler selection and lightweight incremental-build invalidation.
OS3K_TOP := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))/..)
OS3K_TOOLCHAIN ?= $(OS3K_TOP)/toolchain/build/install
CROSS_COMPILE ?= $(OS3K_TOOLCHAIN)/bin/m68k-elf-
export CROSS_COMPILE OS3K_TOOLCHAIN
OS3K_MODE_DIR ?= $(if $(BUILD),$(BUILD),$(if $(BUILD_DIR),$(BUILD_DIR),build))
OS3K_COMPILER_STAMP = $(OS3K_MODE_DIR)/os3k-compile-mode
OS3K_LINK_STAMP = $(OS3K_MODE_DIR)/os3k-link-mode
OS3K_TOOLCHAIN_ID = $(OS3K_TOOLCHAIN)/share/os3k/build-id

.PHONY: FORCE_OS3K_MODES
$(OS3K_COMPILER_STAMP): FORCE_OS3K_MODES $(OS3K_TOP)/toolchain/config.mk
	@mkdir -p $(@D)
	@set -e; $(CROSS_COMPILE)gcc -dM -E -x c /dev/null | grep -q '^\#define __OS3K_ELF_ABI__ 1$$' || { echo 'Build the OS3K ELF toolchain with make toolchain first.' >&2; exit 1; }; \
	{ printf '%s\n' '$(CROSS_COMPILE)' '$(CPPFLAGS)' '$(CFLAGS)'; \
	  $(CROSS_COMPILE)gcc -v 2>&1; cat "$(OS3K_TOOLCHAIN_ID)"; } > "$@.tmp"; \
	if ! cmp -s "$@.tmp" "$@"; then mv "$@.tmp" "$@"; else rm -f "$@.tmp"; fi

$(OS3K_LINK_STAMP): FORCE_OS3K_MODES $(OS3K_COMPILER_STAMP)
	@set -e; { cat "$(OS3K_COMPILER_STAMP)"; printf '%s\n' '$(subst ','"'"',$(LDFLAGS))' '$(subst ','"'"',$(APPLET_LIBS))' '$(OBJ)'; \
	  $(CROSS_COMPILE)ld --version; } > "$@.tmp"; \
	if ! cmp -s "$@.tmp" "$@"; then mv "$@.tmp" "$@"; else rm -f "$@.tmp"; fi
