# Licences and credits

Copyright (c) 2026 RT95-Open contributors.

## What is under which licence

| Part | Licence |
|---|---|
| Everything not listed below | [MIT](LICENSE) |
| `firmware/chirp/`, and the tests that use CHIRP (`test_chirp.py`, `test_link.py`, `test_screen.py`, `test_sound.py`, `pclink.py`) | [GPL-3.0-or-later](LICENSES/GPL-3.0-or-later.txt), like CHIRP itself |
| Fonts: `firmware/fw/fonts.h`, `flasher/assets/*.ttf` | [SIL Open Font License 1.1](LICENSES/OFL-1.1.txt) |

Each source file names its licence at the top, or its folder has a LICENSE file. The CHIRP module is loaded by CHIRP and is not part of the firmware or the app.

## Fonts

- **Barlow Semi Condensed**, Copyright 2017 The Barlow Project Authors ([source](https://github.com/jpt/barlow)): on the radio's screen and in the app
- **Oxanium**, The Oxanium Project Authors: headlines in the app. Text in [`OFL-Oxanium.txt`](flasher/assets/OFL-Oxanium.txt)
- **Archivo**, The Archivo Project Authors: text in the app. Text in [`OFL-Archivo.txt`](flasher/assets/OFL-Archivo.txt)

## Libraries in RT95 Flasher

- [Slint](https://slint.dev), used under the Slint Royalty-free Desktop, Mobile, and Web Applications License 2.0. **Made with Slint.**
- [serialport](https://crates.io/crates/serialport), Mozilla Public License 2.0, unchanged. Its source is at that link.
- About 260 more, nearly all MIT or Apache-2.0. The complete list with the licence texts is in [`flasher/THIRD-PARTY-LICENCES.txt`](flasher/THIRD-PARTY-LICENCES.txt), and in the app under **About > Show all licences**.

## Thanks

This would not exist without people who published what they found out about this radio:

- **Patrick Skillen, MM9PDY**: the hardware, the memory map and the update protocol, in [Codeplug Studio](https://github.com/pskillen/codeplug-studio) and [mm9pdy-firmware](https://github.com/pskillen/mm9pdy-firmware). RT95-Open's patches use the same file format, so his browser flasher can read them. He also makes his own RT95 firmware. It is a separate project, and the two can't be on a radio at the same time.
- **muurk**: the AT-778UV driver for Hamlib
- **The CHIRP project**: the first open driver for this radio family

RT95-Open learned facts from their notes: addresses, message formats, and the list of bytes that a patch of this format may not touch. Its code and texts are its own. None of them, and not Retevis either, made, checked or approved this project.

## Trademarks

Retevis and RT95 belong to their owner. So do CHIRP, Windows, GitHub and the other names here. They are used only to say what this software works with. See also [DISCLAIMER.md](DISCLAIMER.md).
