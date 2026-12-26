# Privacy

RT95 Flasher collects nothing and sends nothing. There is no account, no tracking, no ads and no update check. It works without the internet.

## What it reads

- Files in Downloads, Desktop, Documents and its own folder whose names contain "RT95", to find Retevis's stock firmware.
- From the radio: its model and version, and one block of 16 settings (volume, colors, sounds). It does not read your channels or your callsign.

## What it keeps, only on your computer

In `%LOCALAPPDATA%\RT95-Flasher`:

| File | What is in it |
|---|---|
| `RT95_stock_LCD_V1.41.zip` | A checked copy of the stock firmware, so the way back is always there |
| `choices.json` | The animations and sounds you picked, and that you confirmed the serial number |
| `log.txt` | When you checked or flashed a radio, on which COM port, and how it went |
| `LICENCES.txt` | Licence texts, if you opened them in the app |

Delete the folder whenever you like. Look through `log.txt` before you share it.

## Links

The button **Download page** opens Retevis's website in your browser. Their privacy rules apply there, and GitHub's apply on this page.
