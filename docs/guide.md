# RT95-Open guide

- [Is my radio supported?](#is-my-radio-supported)
- [Install](#install)
- [Go back to stock](#go-back-to-stock)
- [If something goes wrong](#if-something-goes-wrong)
- [What it adds](#what-it-adds)
- [New items in FUNC MENU](#new-items-in-func-menu)
- [Spectrum and search](#spectrum-and-search)
- [Sounds](#sounds)
- [CHIRP](#chirp)

## Is my radio supported?

| Check | Where | Must be |
|---|---|---|
| Model | The label | Retevis RT95 **VOX** |
| Serial number | The label. It begins with the year and the month | **2101 or higher** |
| Firmware of the radio's two processors | Test screen, see below | LCD CPU **V1.11** and RF CPU **V1.11** |

- **Below 2101: stop.** These first-revision radios have other hardware. Retevis's newer firmware, which RT95-Open is built on, is reported to break them for good.
- **2101 to 2312:** the radios that Retevis lists this firmware for.
- **2401 or higher:** a later revision. Retevis doesn't list it. One radio from 2024 was tried so far: it starts and receives. Think of it as less tested.

Retevis also writes serial numbers with a four-digit year, like 202101. That means the same.

**The test screen.** First **save your channels** with the software you use, because a wrong key on that screen can erase them. Then switch the radio off. Hold **FUNC** and **P4** while you switch it on. Turn the knob to read both versions, then switch off. **Press nothing else there**: the MODE setting on that screen erases your channels. If you see other versions, stop here and [open an issue](../../../issues/new/choose).

Other radios of this family (AnyTone AT-778UV, CRT Micron and others) are **not** supported, even if they look the same.

## Install

You need a Windows computer, the RT95 programming cable, and a steady 13.8 V supply.

1. **Save your channels first**, with CHIRP or the software you use. A flash doesn't touch them, but a copy costs nothing.
2. Download **[RT95-Flasher.exe](../../../raw/main/download/RT95-Flasher.exe)** and start it. Windows may warn about an unknown publisher, because the program is not signed: **More info > Run anyway**. To be sure you have the real file, compare its [SHA-256](../SECURITY.md#is-this-download-the-real-one).
3. **Firmware.** Leave RT95-Open chosen. Press **Download page** and save three files from Retevis's site to Downloads: **RT95-LCD-NG-V1.41-20231202** ending in **CDD**, **CDI** and **spi**. Take the ones with **LCD**, not MAIN. The app finds them by itself. Confirm the serial number.
4. **Look and sound.** Pick the start-up animation and its tune, and the picture and sound for a computer. Each pick plays in the app. Key beeps and volume stay as they are on the radio unless you pick them.
5. **Radio check.** With the radio on normally, the app reads the model and saves the sound settings. Only if the radio doesn't start any more, press **Skip**.
6. **Update mode.** Unplug the radio's power. Hold **P1** and push in the big **knob**, plug the power back in, wait two seconds, let go. **The screen must stay completely dark.** If it says UPDATE THE RF CPU, you pressed P3: unplug and start again.
7. **Write.** It takes about 15 to 20 seconds. Then unplug the power, plug it back in, and switch on.

Set your callsign: hold **FUNC**, open **FUNC MENU**, turn the knob back four steps to **CALL**.

Before you transmit for the first time, check the frequency and the power on a dummy load.

**To change only the sounds later**, stop after step 5 and choose *Only change the sounds, don't flash*.

## Go back to stock

Start the app, choose **Retevis stock LCD V1.41**, and do the same steps. If the radio doesn't start, press **Skip** on *Radio check* and go on to *Update mode*. Your channels stay.

## If something goes wrong

| What you see | What to do |
|---|---|
| The app doesn't find the cable | Install the cable's driver from Retevis, then plug the cable in again |
| "The radio didn't answer" | Push the cable in all the way. Close CHIRP and other programs that use it. Unplug the radio's power for a moment. |
| It stopped part way | The radio won't start for now, and that is expected. Put it in update mode again and press **Try again** |
| Dark or frozen after a flash | Start the app, choose the stock firmware, press **Skip** on *Radio check*, put the radio in update mode, and write |
| No sounds at all | The volume (BEEP) is 0. Pick a volume in the app or in FUNC MENU |
| The channels are gone | MODE was changed on the test screen. Write your saved channels back |

Still stuck? [Open an issue](../../../issues/new/choose).

## What it adds

| Feature | How it works |
|---|---|
| New screen | Name, frequency, tone, shift, power and bandwidth together, with smooth fonts. The top bar turns red while transmitting. Menus match. |
| Start-up scene | An antenna keys your callsign in Morse, each letter lights up as it is sent, waves rise and a satellite passes over. It takes about 3.5 seconds. The radio is already working while it plays, and any key or PTT skips it. |
| Your callsign | Hold **FUNC**, open **FUNC MENU**, turn the knob back four steps from the first item to **CALL**. Press the knob, turn it to change the letter, press for the next one. After the seventh it is saved. Up to 7 characters: A-Z, 0-9 and space. In CHIRP it is *Callsign on the start-up screen* (*Starting display* without the module). |
| PC screens | While CHIRP reads the radio, green waves leave the antenna. While it writes, orange waves come in. Both show the percentage and a bar. |
| Computer symbol | A small monitor with a cable in the top bar, while a computer program has the radio open and for 15 seconds after. The radio cannot feel an idle cable: it shares its line with the microphone. |
| Colors | Hold **FUNC**, open **FUNC MENU**, turn the knob back five steps from the first item to **COLOR**, press the knob, turn to choose, press again. Grey (default), Blue, Teal, Green, Violet, Orange, Pink, Night, Day, or Custom. |
| Your own colors | In CHIRP: eight colors, each as `#RRGGBB`. Changing one switches the radio to Custom. |
| Sounds | Three notes at the end of the start-up scene, and a choice of sounds while a computer reads or writes the radio. Each of these, and the key beeps, can be switched off by itself. See [Sounds](#sounds). |
| Spectrum and waterfall | In VFO mode, **hold SCN**. Bars show how strong each frequency is, and under them the waterfall adds one colored line for each sweep. See below. |
| Activity search | From the spectrum, press **SCN** once. It stops on a signal, lets you hear it and finds its CTCSS tone or DCS code by itself. |
| Zones | 8 named zones. The knob, mic Up/Down and scan stay inside the zone. Press the key set to DIR (its label becomes **ZON**): the first press shows the zone, then press again or turn the knob to change it. |
| Long names | 14 characters, on both sides in dual watch. |
| Zone scan | SCN scans only the current zone, using each channel's own scan setting. |
| Skip a busy channel | While scan is stopped on a signal, **hold SCN**. That channel is skipped until you switch off. |
| Transmit frequency | With dual watch off, the lower panel shows the frequency you will transmit on. |
| Transmit guard | Optional, set in CHIRP. *Stock*: transmit as today. *PTT twice*: outside the ham bands, the first press shows PTT AGAIN and a second within 5 seconds transmits. *Ham bands only*: anything else shows TX LOCKED. Ham bands here means 144-148 and 420-450 MHz. If yours are smaller, the guard doesn't cover the difference. |
| Always blocked | NOAA weather channels (162.375-162.575 MHz) and below 137 MHz never transmit, whatever the setting. The radio's own test screen is the exception. |

On the screen: **T** is a tone you send, **TSQ** a tone both ways, **R** a tone only for receive, **D** a DCS code. **S** means the channel is in the scan list.

## New items in FUNC MENU

Hold **FUNC** and open **FUNC MENU**. The five new items are at the end of the list, so turn the knob **back** from the first item:

| Steps back | Item | Choices |
|---|---|---|
| 1 | **KEY BEEP** | ON, OFF |
| 2 | **PC SND** | SCI-FI, BLIPS, SCALE, PACKETS, OFF |
| 3 | **BOOT SND** | ON, OFF |
| 4 | **CALL** | your callsign |
| 5 | **COLOR** | the ten color styles |

Press the knob, turn it to choose, and press it again. For CALL, see *Your callsign* above. At first, KEY BEEP and BOOT SND are ON, PC SND is SCI-FI and COLOR is GREY. If you had an older version, your color stays as it was.

## Spectrum and search

1. Go to VFO mode. Put the **start frequency on side A and the end frequency on side B**, both in the same band. If the two are equal or in different bands, it covers 1 MHz either side of the VFO you are on. The distance between steps is the radio's own STEP setting.
2. **Hold SCN.** The speaker stays silent. The large number is the strongest frequency of the last sweep.
3. **Turn the knob** to move the pointer to any bar. **Press the knob** to go there with the VFO.
4. **Press SCN** to switch between SPECTRUM and SEARCH.
5. In SEARCH, a signal stops it and turns the number green. It tries 51 CTCSS tones, then 104 DCS codes. Turn the knob to skip the signal, or press it to stay there with the tone already set. It moves on 3 seconds after the signal ends.
6. **Any other key, or PTT, ends it** and puts the VFO back exactly as it was. That first PTT press never transmits.

What to expect:

- The radio has one receiver and hears one frequency at a time, so this is not a live picture like an SDR's. At about 68 ms a step, 2 MHz in 25 kHz steps takes about 5.4 seconds, and 500 kHz about 1.4. Short transmissions between two passes are missed.
- The waterfall keeps the last 23 sweeps. It fills from top to bottom and then starts again at the top; the thin line marks the place it has reached.
- A CTCSS tone takes up to about 18 seconds to find, a DCS code up to about 57. If the signal stops, the search waits and goes on when it returns.
- Strength has ten levels, 0 to 9, the same as the radio's own meter.
- These times are from the emulator. If signals are missed on the real radio, choose *Slow* in CHIRP under Settings, *Spectrum and search speed*.
- An inverted DCS code is shown as the normal code that opens the same squelch.

## Limits of the zones

The zone you pick is not remembered after switching off (set the power-on zone in CHIRP). The DIR key no longer flips the screen while zones are on; use DIR in FUNC MENU.

## Sounds

The radio's own BEEP setting is the volume of everything, from 0 to 5. **At 0 everything is silent, the new sounds too**, whatever the items below say. If you hear nothing, look there first. BEEP is in FUNC MENU, and in CHIRP it is *Beep volume*, where 0 is called OFF.

While BEEP is 1 or more, three items choose what you hear:

- **KEY BEEP.** OFF silences every sound that a key or the knob makes, the error tone too. You still hear the start-up sound and the PC sounds, if those are on, the beep when a search finds the tone of a signal, and the alarm when the time-out timer stops a transmission.
- **BOOT SND.** The start-up tune you chose when flashing; as it comes, three rising notes when the last letter of your callsign lights up. Until then the scene is silent. Skipping the scene skips them.
- **PC SND.** What you hear while a computer reads or writes the radio. When it is done and the radio restarts, the radio's own rising chime follows. OFF silences both.

| PC SND | While the computer reads | While it writes |
|---|---|---|
| **SCI-FI** | quick blips and gaps, chosen by the data itself | the same |
| **BLIPS** | steady short blips, high | steady short blips, low |
| **SCALE** | blips that climb with the percentage | blips that go down |
| **PACKETS** | bursts of five with pauses, like packet radio | lower, and closer together |

A PC sound is sent only between two finished blocks of data, so it cannot disturb them. How the sounds come out of the real speaker is not known yet: they have been tested only in the emulator.

At every start the radio turns this volume to 0 and back again within the first second, to mute its old chime. If the power is cut in exactly that moment, BEEP stays at 0 and has to be set again.

## CHIRP

- CHIRP **without** the module, old or new, works as before: it sees an RT95 VOX, it reads and writes the radio, and its downloads, uploads and saved files keep the zones, names, colors and sound settings. It does not show them: you see only the first 6 characters of each name.
- **With** the module: 14-character names, zones on the Banks tab, and an *rt95-open firmware* page under Settings with the colors, sounds, zones, transmit guard and spectrum speed. The sounds are *Start-up sound*, *PC transfer sound* and *Key beeps*, the same three as in FUNC MENU. The file is [`rt95_open.py`](../firmware/chirp/rt95_open.py). To load it: **Help > Developer Mode**, restart CHIRP, then **File > Load Module**.
- If you edit a channel in plain CHIRP, its long name disappears rather than showing the wrong one.
- The module is for current CHIRP (CHIRP-next), so only that can show these settings. Old CHIRP can use the radio without it.
- **Do not write the radio with Retevis's own software** once zones are loaded: it can erase the long names. They use the space of 5-tone entries 1-99, so 5-tone calling is limited to entry 0.
