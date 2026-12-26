#!/bin/sh
# Builds RT95-Flasher.exe on Linux with mingw-w64.
# With rustup, `rustup target add x86_64-pc-windows-gnu` and a plain `cargo build --release --target x86_64-pc-windows-gnu`
# do the same. The extra flags below are only for a Rust without the Windows library (BUILD_STD=1).
set -e
cd "$(dirname "$0")"
EXTRA=
[ -n "$BUILD_STD" ] && EXTRA="-Zbuild-std=std,panic_unwind"
# The names of the folders on this computer stay out of the program.
HIDE="--remap-path-prefix=${CARGO_HOME:-$HOME/.cargo}=cargo --remap-path-prefix=$PWD=."
[ -n "$SYSROOT" ] && HIDE="$HIDE --remap-path-prefix=$SYSROOT=rust"
RUSTFLAGS="-C target-feature=+crt-static -C link-arg=-static $HIDE" cargo build --release --target x86_64-pc-windows-gnu $EXTRA
