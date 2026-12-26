# RT95 Flasher: the app

A Windows program in Rust and [Slint](https://slint.dev). One file, no installer, no internet.

## Build

On Windows with [Rust](https://rustup.rs) and MinGW-w64:

    rustup target add x86_64-pc-windows-gnu
    cargo build --release --target x86_64-pc-windows-gnu

On Linux with `mingw-w64`: `./build-windows.sh`. Plain `cargo run` works on Linux too, which is handy with the pretend radio below.

## Try it without a radio

    python3 tests/fake_radio.py /tmp/COM /tmp/mode /tmp/flash.bin     # after: echo normal > /tmp/mode
    RT95_PORT=/tmp/COM cargo run

Write `update` into the mode file for a radio in update mode. The other modes, for a pulled cable or a refused block, are at the top of that script.

## Test

    cargo test --lib --bins
    RT95_STOCK=stock.zip RT95_MAIN_ZIP=main.zip cargo test

The second line needs Retevis's own files, because it checks that the right one is accepted and the wrong one refused.

## What keeps a radio safe

- An image can only be made from stock files with the right SHA-256, and a patch whose result has the right SHA-256.
- In normal mode the app can write one block of 16 bytes, the settings at 0x3200, and changes only the sound settings in it.
- The two update modes of this radio answer the same over the cable. So the app asks what the screen shows, and writes only if it is completely dark.
- The serial number has to be confirmed first.
- While it writes, the window can't be closed.
