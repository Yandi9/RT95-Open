# Contributing

Thank you for helping. The most useful thing right now is **a report from a real radio**, good or bad. You don't need to write code for that.

## Reports

Use the [issue forms](../../issues/new/choose). They ask for what is needed. Never attach:

- Retevis's firmware files
- your channel file (`.img`), because it holds your callsign and channels
- a photo of the label with your full serial number. The first four digits are enough.

## Code

| Folder | What | Language |
|---|---|---|
| [`firmware/`](firmware) | The front-panel firmware, its build tool, the emulator and the tests | C, Python |
| [`firmware/chirp/`](firmware/chirp) | The CHIRP module | Python, GPL |
| [`flasher/`](flasher) | RT95 Flasher, the Windows app | Rust, Slint |
| [`docs/`](docs) | Guide and hardware notes | Markdown |

1. For anything bigger than a small fix, open an issue first.
2. Keep pull requests small, one subject each.
3. Say how you tested: in the emulator, on a real radio, or both. Write "emulator only" if that is so.
4. For firmware changes, run the tests in `firmware/tests` as far as they work with your channel list ([more about that](firmware/README.md#test)). All of them are run before a release. Free space is tight: the largest version has 0 bytes left.

**Rules that don't bend**

- Never loosen a check in `flasher/src/firmware.rs` or `flasher/src/link.rs`.
- Only the front panel is written. Nothing here may build or send a main-board image.
- Nothing may transmit unless the user pressed PTT (or uses VOX, as in stock).
- No Retevis code, logos or pictures.

## Licence of your work

What you send in comes under the licence of the folder it goes into: MIT, or GPL-3.0-or-later for the files that say so. Sign off your commits (`git commit -s`) to confirm the [Developer Certificate of Origin](https://developercertificate.org/): you wrote it, or you have the right to pass it on under that licence.
