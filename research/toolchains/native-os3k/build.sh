#!/bin/sh
# Build isolated tools from checksum-pinned upstream releases.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
workspace=$(CDPATH= cd -- "$here/../../../.." && pwd)
work=${NATIVE_WORK:-"$workspace/.research-work/os3k-native-toolchain"}
jobs=${JOBS:-4}
mode=${1:-all}
mkdir -p "$work/install/bin"
fetch() {
    archive=$1 expected=$2 url=$3
    if [ ! -f "$work/$archive" ]; then
        curl -fL "$url" -o "$work/$archive.tmp"
        mv "$work/$archive.tmp" "$work/$archive"
    fi
    printf '%s  %s\n' "$expected" "$work/$archive" | sha256sum -c -
}
if [ "$mode" = binutils ] || [ "$mode" = all ]; then
    fetch binutils-2.40.tar.xz 0f8a4c272d7f17f369ded10a4aca28b8e304828e95526da482b0ccc4dfc9d8e1 https://ftp.gnu.org/gnu/binutils/binutils-2.40.tar.xz
    if [ ! -f "$work/binutils-2.40/.os3k-patched" ]; then
        # Source directories must be pristine or owned by this script.
        if [ -d "$work/binutils-2.40" ]; then
            echo 'Existing unmarked binutils source: choose a fresh NATIVE_WORK.' >&2; exit 1
        fi
        tar -xf "$work/binutils-2.40.tar.xz" -C "$work"
        (cd "$work/binutils-2.40" && patch -p1 < "$here/patches/binutils-2.40-os3k.patch")
        sha256sum "$here/patches/binutils-2.40-os3k.patch" | cut -d' ' -f1 > "$work/binutils-2.40/.os3k-patched"
    fi
    test "$(cat "$work/binutils-2.40/.os3k-patched")" = "$(sha256sum "$here/patches/binutils-2.40-os3k.patch" | cut -d' ' -f1)" || {
        echo 'Binutils patch changed: select a fresh NATIVE_WORK.' >&2; exit 1;
    }
    mkdir -p "$work/build-binutils"
    (cd "$work/build-binutils"
     if [ ! -f Makefile ]; then
         "$work/binutils-2.40/configure" --target=m68k-linux-gnu --prefix="$work/install" \
          --disable-nls --disable-werror --disable-gdb --disable-gdbserver \
          --disable-gprofng --disable-sim --disable-gas --disable-gprof --without-debuginfod
     fi
     make -j"$jobs" all-ld
     make install-ld)
fi
# Keep all other binutils, including objcopy, as the unmodified system tools.
for tool in as ar ranlib nm objcopy objdump readelf size strip; do
    ln -sf "/usr/bin/m68k-linux-gnu-$tool" "$work/install/bin/m68k-linux-gnu-$tool"
done
if [ "$mode" = gcc ] || [ "$mode" = all ]; then
    fetch gcc-12.2.0.tar.xz e549cf9cf3594a00e27b6589d4322d70e0720cdd213f39beb4181e06926230ff https://ftp.gnu.org/gnu/gcc/gcc-12.2.0/gcc-12.2.0.tar.xz
    if [ ! -f "$work/gcc-12.2.0/.os3k-patched" ]; then
        if [ -d "$work/gcc-12.2.0" ]; then
            echo 'Existing unmarked GCC source: choose a fresh NATIVE_WORK.' >&2; exit 1
        fi
        tar -xf "$work/gcc-12.2.0.tar.xz" -C "$work"
        (cd "$work/gcc-12.2.0"
         patch -p1 < "$here/patches/gcc-12.2.0-a5.patch"
         patch -p1 < "$here/patches/gcc-12.2.0-relative.patch")
        cat "$here/patches/gcc-12.2.0-a5.patch" "$here/patches/gcc-12.2.0-relative.patch" | sha256sum | cut -d' ' -f1 > "$work/gcc-12.2.0/.os3k-patched"
    fi
    test "$(cat "$work/gcc-12.2.0/.os3k-patched")" = "$(cat "$here/patches/gcc-12.2.0-a5.patch" "$here/patches/gcc-12.2.0-relative.patch" | sha256sum | cut -d' ' -f1)" || {
        echo 'GCC patch changed: select a fresh NATIVE_WORK.' >&2; exit 1;
    }
    mkdir -p "$work/build-gcc"
    (cd "$work/build-gcc"
     if [ ! -f Makefile ]; then
         "$work/gcc-12.2.0/configure" --target=m68k-linux-gnu --enable-languages=c \
          --disable-bootstrap --disable-multilib --disable-nls --disable-werror \
          --enable-checking=release --without-isl --with-sysroot=/usr/m68k-linux-gnu \
          --with-native-system-header-dir=/include --with-as=/usr/bin/m68k-linux-gnu-as \
          --with-ld="$work/install/bin/m68k-linux-gnu-ld" --with-pkgversion=Betawise-OS3K-prototype \
          CFLAGS='-O2 -g0' CXXFLAGS='-O2 -g0'
     fi
     make -j"$jobs" all-gcc)
    # Reuse Debian's target headers and runtime; do not install a new target ABI.
    cat > "$work/install/bin/m68k-linux-gnu-gcc" <<DRIVER
#!/bin/sh
exec "$work/build-gcc/gcc/xgcc" -B"$work/build-gcc/gcc/" -B/usr/lib/gcc-cross/m68k-linux-gnu/12/ "\$@"
DRIVER
    chmod +x "$work/install/bin/m68k-linux-gnu-gcc"
fi
case "$mode" in all|gcc|binutils) ;; *) echo 'Usage: build.sh [all|gcc|binutils]' >&2; exit 2;; esac
