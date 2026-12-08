APPLET_DIRS = $(patsubst %/Makefile,%,$(wildcard */Makefile))

# Excluded applets do not build; experimental applets build but are not bundled.
EXCLUDED_APPLETS ?= EhBASIC
EXPERIMENTAL_APPLETS ?= FileManager BetaWriter Fizmo
SUBDIRS = $(filter-out $(EXCLUDED_APPLETS),$(APPLET_DIRS))

CLEAN_SUBDIRS = $(APPLET_DIRS)

include ../Makefile.common

# Build validation includes experimental images; the normal bundle excludes them.
# Run after building; paths are relative to the repository root.
# BibleWise defaults to KJV only, even when optional translation builds exist.
.PHONY: built-applets published-applets
built-applets: IMAGE_APPLETS = $(SUBDIRS)
published-applets: IMAGE_APPLETS = $(filter-out $(EXPERIMENTAL_APPLETS),$(SUBDIRS))
built-applets published-applets:
	@bash -c 'shopt -s globstar nullglob; \
	  for image in ../fonts/build/**/*.OS3KApp; do printf "%s\n" "$${image#../}"; done; \
	  for applet in $(IMAGE_APPLETS); do \
	    for image in "$$applet"/build/**/*.OS3KApp; do \
	      case "$$image" in \
	        MicroPython/*) [[ "$$image" == MicroPython/build/MicroPython-*.OS3KApp ]] || continue ;; \
	        BibleWise/*) [[ "$$image" == BibleWise/build/KJV/BibleWise.OS3KApp ]] || continue ;; \
	        BrainWise/*) [[ "$$image" == BrainWise/build/BrainWise.OS3KApp ]] || continue ;; \
	        BetaWriter/*) [[ "$$image" == BetaWriter/build/a000/BetaWriter.OS3KApp ]] || continue ;; \
	      esac; \
	      printf "applets/%s\n" "$$image"; \
	    done; \
	  done'


.PHONY: fonts
ifneq ($(BETAWISE_FONTS_READY),1)
all: fonts
UCBLogo: fonts
endif
fonts:
	+$(MAKE) -C ../fonts all
clean: clean-fonts
.PHONY: clean-fonts
clean-fonts:
	+$(MAKE) -C ../fonts clean
