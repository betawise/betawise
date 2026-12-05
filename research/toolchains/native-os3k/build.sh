#!/bin/sh
# Build isolated tools from checksum-pinned upstream releases.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
workspace=$(CDPATH= cd -- "$here/../../../.." && pwd)
work=${NATIVE_WORK:-"$workspace/.research-work/os3k-elf-toolchain"}
jobs=${JOBS:-4}
mode=${1:-all}
target=m68k-elf
mkdir -p "$work/install/bin"
work=$(CDPATH= cd -- "$work" && pwd)
sha256() {
    if command -v sha256sum >/dev/null 2>&1; then sha256sum "$@";
    else shasum -a 256 "$@"; fi
}
fetch() {
    archive=$1 expected=$2 url=$3
    if [ ! -f "$work/$archive" ]; then
        curl -fL "$url" -o "$work/$archive.tmp"
        mv "$work/$archive.tmp" "$work/$archive"
    fi
    printf '%s  %s\n' "$expected" "$work/$archive" | sha256 -c -
}
if [ "$mode" = binutils ] || [ "$mode" = all ]; then
    fetch binutils-2.40.tar.xz 0f8a4c272d7f17f369ded10a4aca28b8e304828e95526da482b0ccc4dfc9d8e1 https://ftp.gnu.org/gnu/binutils/binutils-2.40.tar.xz
    if [ ! -f "$work/binutils-2.40/.os3k-patched" ]; then
        # Source directories must be pristine or owned by this script.
        if [ -d "$work/binutils-2.40" ]; then
            echo 'Existing unmarked binutils source: choose a fresh NATIVE_WORK.' >&2; exit 1
        fi
        tar -xf "$work/binutils-2.40.tar.xz" -C "$work"
        (cd "$work/binutils-2.40"
         patch -p1 < "$here/patches/binutils-2.40-os3k.patch"
         patch -p1 < "$here/patches/binutils-2.40-elf-header.patch")
        cat "$here/patches/binutils-2.40-os3k.patch" "$here/patches/binutils-2.40-elf-header.patch" | sha256 | cut -d' ' -f1 > "$work/binutils-2.40/.os3k-patched"
    fi
    test "$(cat "$work/binutils-2.40/.os3k-patched")" = "$(cat "$here/patches/binutils-2.40-os3k.patch" "$here/patches/binutils-2.40-elf-header.patch" | sha256 | cut -d' ' -f1)" || {
        echo 'Binutils patch changed: select a fresh NATIVE_WORK.' >&2; exit 1;
    }
    mkdir -p "$work/build-binutils"
    (cd "$work/build-binutils"
     if [ ! -f Makefile ] || ! grep -q -- --enable-deterministic-archives config.status; then
         "$work/binutils-2.40/configure" --target="$target" --prefix="$work/install" \
          --enable-deterministic-archives --disable-nls --disable-werror --disable-gdb --disable-gdbserver \
          --disable-gprofng --disable-sim --disable-gprof --without-debuginfod
     fi
     make -j"$jobs" all-ld all-gas all-binutils
     make install-ld install-gas install-binutils)
fi
# Upgrade only a builder-owned tree with the exact previous patch stamp.
# cc1 is unchanged: these two upstream commits touch libgcc sources only.
patch_softfloat() {
    gcc_tree="$work/gcc-12.2.0"
    base_stamp=$(cat "$here/patches/gcc-12.2.0-a5.patch" "$here/patches/gcc-12.2.0-relative.patch" "$here/patches/gcc-12.2.0-elf-runtime.patch" | sha256 | cut -d' ' -f1)
    runtime_stamp=$(cat "$here/patches/gcc-12.2.0-a5.patch" "$here/patches/gcc-12.2.0-relative.patch" "$here/patches/gcc-12.2.0-elf-runtime.patch" "$here/patches/gcc-12.2.0-m68k-softfloat.patch" | sha256 | cut -d' ' -f1)
    test -f "$gcc_tree/.os3k-patched" || {
        echo 'Build the GCC stage first.' >&2; exit 1;
    }
    if [ "$(cat "$gcc_tree/.os3k-patched")" = "$base_stamp" ]; then
        (cd "$gcc_tree"
         patch --dry-run --batch --forward -p1 < "$here/patches/gcc-12.2.0-m68k-softfloat.patch"
         patch --batch --forward -p1 < "$here/patches/gcc-12.2.0-m68k-softfloat.patch")
        printf '%s\n' "$runtime_stamp" > "$gcc_tree/.os3k-patched"
    fi
    test "$(cat "$gcc_tree/.os3k-patched")" = "$runtime_stamp" || {
        echo 'GCC patch changed: select a fresh NATIVE_WORK.' >&2; exit 1;
    }
}
if [ "$mode" = gcc ] || [ "$mode" = all ]; then
    fetch gcc-12.2.0.tar.xz e549cf9cf3594a00e27b6589d4322d70e0720cdd213f39beb4181e06926230ff https://ftp.gnu.org/gnu/gcc/gcc-12.2.0/gcc-12.2.0.tar.xz
    if [ ! -f "$work/gcc-12.2.0/.os3k-patched" ]; then
        if [ -d "$work/gcc-12.2.0" ]; then
            echo 'Existing unmarked GCC source: choose a fresh NATIVE_WORK.' >&2; exit 1
        fi
        tar -xf "$work/gcc-12.2.0.tar.xz" -C "$work"
        (cd "$work/gcc-12.2.0"
         patch -p1 < "$here/patches/gcc-12.2.0-a5.patch"
         patch -p1 < "$here/patches/gcc-12.2.0-relative.patch"
         patch -p1 < "$here/patches/gcc-12.2.0-elf-runtime.patch")
        cat "$here/patches/gcc-12.2.0-a5.patch" "$here/patches/gcc-12.2.0-relative.patch" "$here/patches/gcc-12.2.0-elf-runtime.patch" | sha256 | cut -d' ' -f1 > "$work/gcc-12.2.0/.os3k-patched"
    fi
    patch_softfloat
    mkdir -p "$work/build-gcc"
    (cd "$work/build-gcc"
     if [ ! -f Makefile ]; then
         "$work/gcc-12.2.0/configure" --target="$target" --prefix="$work/install" --enable-languages=c \
          --disable-bootstrap --disable-multilib --disable-nls --disable-werror \
          --enable-checking=release --without-isl --with-newlib --without-headers \
          --disable-shared --disable-threads --disable-libssp --disable-libquadmath \
          --disable-libgomp --disable-libatomic --with-cpu=68000 \
          --with-as="$work/install/bin/$target-as" \
          --with-ld="$work/install/bin/$target-ld" --with-pkgversion=Betawise-OS3K \
          CFLAGS='-O2 -g0' CXXFLAGS='-O2 -g0'
     fi
     make -j"$jobs" all-gcc
     make install-gcc)

fi
if [ "$mode" = runtime ] || [ "$mode" = math ] || [ "$mode" = all ]; then
    patch_softfloat
    fetch newlib-4.2.0.20211231.tar.gz c3a0e8b63bc3bef1aeee4ca3906b53b3b86c8d139867607369cb2915ffc54435 https://sourceware.org/pub/newlib/newlib-4.2.0.20211231.tar.gz
    if [ ! -d "$work/newlib-4.2.0.20211231" ]; then
        tar -xf "$work/newlib-4.2.0.20211231.tar.gz" -C "$work"
    fi
    if [ ! -f "$work/newlib-4.2.0.20211231/.os3k-math-patched" ]; then
        (cd "$work/newlib-4.2.0.20211231"
         patch -p1 < "$here/patches/newlib-4.2.0-standalone-math.patch")
        sha256 "$here/patches/newlib-4.2.0-standalone-math.patch" | cut -d' ' -f1 > "$work/newlib-4.2.0.20211231/.os3k-math-patched"
    fi
    test "$(cat "$work/newlib-4.2.0.20211231/.os3k-math-patched")" = "$(sha256 "$here/patches/newlib-4.2.0-standalone-math.patch" | cut -d' ' -f1)" || {
        echo 'Math patch changed: select a fresh NATIVE_WORK.' >&2; exit 1;
    }
    export PATH="$work/install/bin:$PATH"
    mkdir -p "$work/build-standalone-math"
    (cd "$work/build-standalone-math"
     if [ ! -f Makefile ]; then
         "$work/newlib-4.2.0.20211231/configure" --target="$target" \
          --prefix="$work/install" --disable-multilib --disable-nls \
          --disable-newlib-supplied-syscalls --disable-newlib-multithread \
          CFLAGS_FOR_TARGET='-Os -ffunction-sections -fdata-sections'
     fi
     make configure-target-newlib)
    math_build="$work/build-standalone-math/$target/newlib"
    make -C "$math_build" stmp-targ-include
    # Install headers without building Newlib libc or defaulting to libm.
    mkdir -p "$work/install/$target/include" "$work/install/$target/lib"
    cp -R "$work/newlib-4.2.0.20211231/newlib/libc/include/." "$work/install/$target/include/"
    cp -R "$math_build/targ-include/." "$work/install/$target/include/"
    # Firmware libc and applet-local math are the default. Keep shared math
    # out of both the installation and the default link group.
    rm -f "$work/install/$target/lib/libc.a" "$work/install/$target/lib/libg.a"
    if [ "$mode" != math ]; then
        rm -f "$work/install/$target/lib/libm.a" "$work/install/$target/lib/libos3k-support.a"
        (cd "$work/build-gcc"
         make -j"$jobs" all-target-libgcc
         make install-target-libgcc)
    else
        make -C "$math_build/libm" -j"$jobs" AR_FLAGS=rcs all
        cp "$math_build/libm/libm.a" "$work/install/$target/lib/libm.a"
        "$work/install/bin/$target-ranlib" "$work/install/$target/lib/libm.a"
        mkdir -p "$work/build-runtime-support"
        (cd "$work/build-runtime-support"
     "$work/install/bin/$target-gcc" -Os -ffunction-sections -fdata-sections -c "$here/runtime/math-errno.c" -o math-errno.o
     "$work/install/bin/$target-gcc" -Os -ffunction-sections -fdata-sections -c "$here/runtime/math-signgam.c" -o math-signgam.o
     "$work/install/bin/$target-ar" rcs "libos3k-support.a.$$" math-errno.o math-signgam.o
     mv "libos3k-support.a.$$" "$work/install/$target/lib/libos3k-support.a")
    fi
fi
case "$mode" in all|gcc|binutils|runtime|math) ;; *) echo 'Usage: build.sh [all|gcc|binutils|runtime|math]' >&2; exit 2;; esac
