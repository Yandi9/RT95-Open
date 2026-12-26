# Changelog

Versions of the firmware (RT95-Open) and of the app (RT95 Flasher) have their own numbers.

## RT95 Flasher 1.2.0, RT95-Open 0.7.0 (first public release)

**App**

- Finds Retevis's three separate downloads by itself, and has a button to their download page
- Asks you to confirm the serial number before it goes on, because older radios can be ruined
- Pick from 10 start-up animations, 5 start-up tunes, 6 computer animations and 4 transfer sounds, with a live preview
- Changes sounds, key beeps and volume over the cable without flashing
- Reads the model of the radio before it writes (you can skip this if the radio doesn't start), and checks every file by its SHA-256

**Firmware**

- The start-up animation begins about 0.6 seconds sooner
- What the radio receives stays silent until the start-up animation ends
- A transmit request left over from before the radio was switched off is dropped at the start
- If the radio's main board misses the message that starts the receiver, it is asked again until it answers

## RT95-Open 0.6.0

- Start-up sound, sounds for PC transfers, and an on/off item for each of them and for the key beeps
- First version on a real radio: it starts and receives

## Before that

- 0.5: animations while a computer reads or writes, and a symbol for the cable
- 0.4: start-up animation with your callsign in Morse, and an item to change the callsign
- 0.3: spectrum, waterfall and activity search with CTCSS and DCS finder, color styles
- 0.2: the new screen
- 0.1: zones, long names, zone scan and transmit guard
