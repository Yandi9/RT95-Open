# RT95-Open: the firmware

New code for the front panel of the Retevis RT95 VOX. It is added to Retevis's own LCD V1.41, which you need as a file of your own: it is not in this repository.

## Build

    python3 tools/build.py STOCK_DIR build
    python3 tools/build.py STOCK_DIR build --scene 5 --pc 3 --tune 1

`STOCK_DIR` holds the three LCD V1.41 files, loose or in the zips from Retevis. You get `build/rt95-open-0.7.0.patch.json`. It has this project's code, and the 256 bytes of the original that it replaces. The radio has room for one start-up scene, one computer picture and one tune at a time. The lists are at the top of `tools/build.py`.

You need clang, lld and Python 3.

## Test

The tests run the real stock firmware and the new one side by side in an emulator, and compare what they send to the radio's main board. You need Python with `unicorn` and `pillow`, and two radio images: one as CHIRP saves it (`RAW.img`), and the same with zones and long names, made by `tests/test_chirp.py` (`CONFIGURED.img`).

    python3 tests/test_radio.py STOCK_DIR build RAW.img CONFIGURED.img
    python3 tests/test_sweep.py STOCK_DIR build CONFIGURED.img
    python3 tests/test_call.py STOCK_DIR build CONFIGURED.img
    python3 tests/test_stack.py STOCK_DIR build CONFIGURED.img
    python3 tests/test_power.py STOCK_DIR build CONFIGURED.img
    python3 tests/test_screen.py CHIRP_DIR STOCK_DIR build CONFIGURED.img
    python3 tests/test_sound.py CHIRP_DIR STOCK_DIR build CONFIGURED.img
    python3 tests/test_chirp.py CHIRP_DIR RAW.img OUT.img
    python3 tests/test_link.py CHIRP_DIR build/obj/patched.CDD RAW.img CONFIGURED.img
    python3 tests/test_variants.py BUILD_DIR DEFAULT_BUILD_DIR CONFIGURED.img SCENE PC TUNE - full

The tests were written around one owner's channel list, which is private and not here. With yours, those that look for certain channels and zones will fail. A made-up example list is welcome as a contribution.

An emulator is not a radio. It shows that the logic is right, not how it sounds or how the RF side behaves.

## Files

| File | What is in it |
|---|---|
| `fw/head.c`, `fw/head.ld` | Where the new code meets the stock firmware |
| `fw/ui.c`, `fw/fonts.h` | The screen, the menus, the start-up scene |
| `fw/scenes.h`, `fw/pcviews.h` | The other start-up scenes and computer pictures |
| `fw/x95.c` | Zones, long names, zone scan, transmit guard |
| `fw/sweep.c` | Spectrum, waterfall and activity search |
| `fw/sound.c` | Sounds |
| `chirp/rt95_open.py` | The CHIRP module (GPL-3.0-or-later) |

What the hardware can and can't do is in [docs/hardware.md](../docs/hardware.md).
