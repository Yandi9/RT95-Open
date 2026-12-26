# RT95 VOX: what the radio is and what it can do

Sources: disassembly of LCD V1.41 and MAIN V1.61, Codeplug Studio's RT95 reference, the CHIRP and Hamlib drivers, and the Retevis manual. "Inferred" means not confirmed on hardware.

## Inside

| Part | What | Notes |
|---|---|---|
| Front panel | Nations N32G43x, Cortex-M4 (inferred from its register layout) | Firmware at 0x08002000, 105,628 bytes stock; 128 KB of flash. Runs a small real-time OS. Draws the 160 x 128 screen, reads keys, runs scan, talks to the PC cable |
| RF board | GD32F1x0, Cortex-M3 | 64 KB of flash with only 708 bytes free. Runs the RF chip, power control, squelch and the memory chip |
| RF chip | AT1846S | One receiver. Dual watch switches between two channels; it does not hear both at once |
| Memory chip | 16 or 32 KB | Channels at 0x0000, settings at 0x3200, calibration at 0x3B00-0x3FFF |

Both firmwares are unencrypted. Each has its own update mode: P1 + knob for the front panel (blank screen), P3 + knob for the RF board (UPDATE THE RF CPU).

## Band modes

Set with MODE on the FUNC + P4 test screen. **Changing it erases the channel list at the next start.**

| MODE | VHF | UHF |
|---|---|---|
| 1 | 144-148 | 430-440 |
| 2 (unlocked) | 136-174 | 400-490 |
| 3 | 144-146 | 430-440 |

The limits are the same for receive and transmit. The power calibration tables cover exactly 136-174 and 400-490 MHz, so there is no safe transmit range beyond MODE 2.

## Stock functions

- **Channels:** 200, 6-character names, 25/20/12.5 kHz, three power levels, repeater shift, reverse, talkaround, transmit off, busy lockout
- **Tones:** CTCSS (51 plus one custom), DCS (normal and inverted), DTMF with 16 memories, 5-tone, 1000/1450/1750/2100 Hz tone burst, PTT ID, remote stun and kill
- **Scan:** channel, VFO, CTCSS and DCS scan; time, carrier or search resume; 5/10/15 s pause
- **Operation:** VOX, dual watch, time-out timer 1-30 min, auto power off, monitor, key lock, power-on password, 180-degree screen, 3 brightness levels, speaker and mic-speaker selection, mic level
- **Keys:** P1-P6 in two groups, and PA-PD on the microphone

## Worth adding next

| Idea | Verdict |
|---|---|
| Priority channel, scan starting by itself at power-on, time-out countdown, ID reminder | Front panel only; straightforward |
| NOAA weather channel list, satellite tuning with Doppler steps | Front panel only; more work |
| APRS transmit | Needs RF board changes, and that chip is nearly full |
| DMR or other digital voice, AM aircraft reception, true dual receive, 220 MHz | **Not possible.** The parts are not in the radio |

## Spectrum on one receiver

The RF board reports signal strength (0-9) for the one frequency it is tuned to, so a spectrum has to be swept step by step: about 15 steps a second in the emulator. A tone search needs about 350 ms for each tone, the time stock's own tone scan takes. The RF board has no command that names the tone it hears.

## The mic jack and the computer

The programming cable and the microphone use the same jack and the same serial line, which rests at the same level with either. So the front panel cannot tell an idle cable from a microphone. It does know when a program has opened a session (0x20000018 for CHIRP, 0x20000019 for remote control).

## Sounds

The RF board makes every beep. The front panel sends 0xA2 and a number, and the RF board plays that entry of a table: pairs of a note and a length in 10 ms. A note N is 76800 / N Hz (calculated from the timer settings, not measured). It checks for one on every pass of its main loop, also while a PC is connected.

| No. | Sound |
|---|---|
| 1 | 853 Hz, 0.12 s |
| 2 | 480 Hz, 0.12 s |
| 3 | rising 1097, 1280, 1536, 1920 Hz: the start-up chime |
| 4 | 480 Hz, 0.17 s |
| 5, 6 | falling 1280, 960 Hz |
| 7, 9 | 960 Hz twice |
| 8, 11 | 960 Hz five times |
| 12 | 800 Hz six times, fast |
| 13 | after 1.7 s: 502, 705, 904 Hz |
| 14, 15 | after 1.6 s: 1600 Hz for 1 s, once or twice |
| 16 | a siren that goes on until another sound is sent |

The volume is settings byte 0x3200, 0 to 5: the BEEP item, *Beep volume* in CHIRP. 0 mutes all of them, the ones RT95-Open adds too.

**Sound 3 is more than a sound.** The RF board writes the whole set-up of its receiver chip when it gets it, and nothing else makes it do that. It must be sent at every start. RT95-Open sends it with the volume at 0.

Setting the receiver up takes the RF board about half a second (nine pauses of 50 in its timer's units, read from its code, not measured). In that time it plays no sounds and answers nothing. Stock waits another half second after it before it draws its first screen. RT95-Open starts its scene before that wait. No start-up sound comes in the first 0.7 s of a scene; if one still would, it waits. If the RF board has missed sound 3 six times, stock asks again about every half second; until it is through, RT95-Open sends no sound of its own, because both use the same variable and the receiver would never be set up.

**The speaker flag.** Message 0x9D carries the byte at 0x2000005C. Bit 1 keeps the speaker off for what is received, while the RF board's own sounds are still heard. RT95-Open sets it before sound 3 and clears it when the start-up scene ends. The spectrum uses it too. Keys are ignored until stock's start-up is done (screen number 8 at 0x20000114), and the scene doesn't change that.

A new sound replaces the one playing at once. While one is playing, the next skips its first pause. So sending 13 again within 0.18 s keeps the speaker silent without closing it, and notes can be cut to any length.

### KEY BEEP

Stock has one routine that sends a sound, at 0x08003968. It takes the number from 0x200002DA, and while BEEP is 0 it sends nothing but sound 3. In stock, what asks it for a beep is a key or knob action, the error tone included, with three exceptions: sound 3 at the start, sound 8 when the time-out timer has stopped a transmission, and sound 2 when a VOX transmission is refused. RT95-Open puts a jump at its entry: with KEY BEEP off, the request is dropped there, unless it is for sound 3 or 8 or RT95-Open's own code is making the sound. So the start-up sound, the transfer sounds, the chime after a transfer and the beep of a search that has found a tone are still heard.

### BOOT SND

Sound 13, sent twice so that it skips its long first pause, when the last letter of the callsign lights up. With BOOT SND off it is left out. The silent sound 3 is sent either way.

### PC SND

A transfer goes in blocks of 16 bytes. When the task that handles the PC has finished one, it asks for the percentage to be drawn again (0x08011FE0). RT95-Open sends its sound there, in the same task. So a sound always falls between two finished blocks and cannot disturb the data. It is sent once and not repeated if the RF board misses it, so the computer never waits long. "Rest" is sound 13, which ends the note before it and is itself replaced before its first note.

*n* is the number of the block, its address / 16. The notes are the first ones of sounds 2, 12, 1, 7 and 5: 480, 800, 853, 960 and 1280 Hz.

| PC SND | Reading | Writing |
|---|---|---|
| SCI-FI | Even *n*: a note or a rest, picked by the data. Odd *n*: rest | The same |
| BLIPS | 1280 Hz every 6 blocks | 480 Hz every 4 blocks |
| SCALE | A note every 6 blocks, in five steps from 480 up to 1280 Hz | Every 4 blocks, from 1280 down to 480 Hz |
| PACKETS | 853, 1280, 853, 960, 480 Hz in five blocks, then 19 blocks of nothing | 853, 480, 853, 480, 480 Hz, then 11 blocks |
| OFF | Nothing | Nothing |

Between the notes of BLIPS and SCALE, the first block and every second one after it is a rest. For SCI-FI, *v* = 37 *n* + 11, then for each byte of the block *v* = (31 *v* + byte) mod 65536. If bits 5-6 of *v* are 0 it is a rest; otherwise bits 7-8 pick 480, 853, 960 or 1280 Hz. The last three blocks of a transfer get sound 1, which ends by itself. After that the radio restarts and sound 3 is heard at the BEEP volume, or silent with PC SND off.

## Settings byte 0x3203

Stock uses this byte for nothing. RT95-Open keeps four settings in it, as one sum, and stock's own settings command saves it with the rest:

    byte = style + 10 * transfer + 50 * start_off + 100 * key_off

| Part | Values | Read it with |
|---|---|---|
| style | 0-9: the ten color styles | byte % 10 |
| transfer (PC SND) | 0-4: SCI-FI, BLIPS, SCALE, PACKETS, OFF | byte / 10 % 5 |
| start_off (BOOT SND) | 0 on, 1 off | byte / 50 % 2 |
| key_off (KEY BEEP) | 0 on, 1 off | byte / 100 % 2 |

Violet with PACKETS and no key beeps is 4 + 30 + 100 = 134. Byte 0 is the default: grey, SCI-FI, start-up sound on, key beeps on. Older versions stored only the style, 0-9, which still means the same. 200 and up are never written; they read as the same byte less 200.

CHIRP without the module does not know this byte and writes it back as it read it.

## Writing the start-up text

The text is at 0x1980 in the memory chip, 7 characters. The RF board has no command for it alone, but its general write (0xA6, state 4) takes 16 bytes at any address. It also sets bit 7 of settings byte 0x321B, a mark that a PC is writing; saving the settings (0x8D) clears it.

## Stock bugs found on the way

- RF board, command 0x93 (write the scan list) stores into the channel-occupied list instead. RT95-Open never sends it.
- Switching off draws the CLOSING screen from a task whose stack is too small for it, so it runs over into the settings in memory. RT95-Open lets the display task draw it instead.
- The main-loop task has about 282 bytes of stack and comes close to using all of it. RT95-Open runs its own work on a separate stack.
