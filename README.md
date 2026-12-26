<p align="center">
  <img src="docs/images/banner.png" alt="RT95-Open, free firmware for the Retevis RT95 VOX, with three of its screens" width="100%">
</p>

> [!CAUTION]
> **Please don't install RT95-Open or use the app right now (26 December 2026).** The first real radio that 0.7.0 was written to has had a black screen since then. Writing 0.6.0 and then Retevis's own firmware worked without errors, but **the radio still doesn't start**. The cause isn't known yet. Microsoft Defender also removed the app on that computer. This page will say when it is safe again.
>
> **Did you already flash it?** If your radio works, leave it as it is. If it doesn't, please [tell us](../../issues/new/choose) what you see before you write anything else to it. Don't switch off your antivirus for this app.

<p align="center">
  <a href="docs/guide.md"><img src="https://img.shields.io/badge/Read_the_guide-3b3e41?style=for-the-badge" alt="Read the guide"></a>
</p>

<p align="center">
  <b>Only for the Retevis RT95 VOX with a serial number of 2101 or higher.</b>
  <a href="#is-my-radio-supported">Check yours first</a>. Older radios can break for good.
</p>

<p align="center">
  <b>Your RT95 VOX can do a lot more than it came with.</b><br>
  A modern screen, a spectrum with a waterfall, a search that finds the tone for you, zones, long names,<br>
  and a start-up animation that keys your own callsign in Morse.<br>
  Free and open, and the same app can put the original firmware back.
</p>

<p align="center">
  <img src="docs/images/startup-animations.gif" alt="The ten start-up animations playing side by side, with the placeholder callsign N0CALL">
</p>

> [!IMPORTANT]
> **This is a beta.** Version 0.6 starts and receives on one real radio. Version 0.7 has only run in an emulator so far, where it passed every test. Nobody has measured the transmitter yet, so check it on a dummy load first, and [tell us how it went](../../issues/new/choose).

## What you get

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>See the band</h3>
      In VFO mode, hold <b>SCN</b>. Bars show how strong each frequency is, and the waterfall keeps the last 23 sweeps. Set your own start and end frequency. Turn the knob to a signal and press it to go there.
    </td>
    <td width="50%"><img src="docs/images/spectrum.gif" alt="Spectrum and waterfall filling, then the search finding a signal and its tone"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/colors.png" alt="The channel screen in the nine color styles"></td>
    <td width="50%" valign="top">
      <h3>Make it yours</h3>
      Nine color styles, or choose all eight colors one by one. Your callsign at start-up. Ten start-up animations, five tunes, six animations for when a computer reads or writes the radio, and four sounds to go with them.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Find who is talking</h3>
      The <b>activity search</b> stops on a signal, lets you listen, and works out its CTCSS tone or DCS code by itself. Press the knob to stay there with the tone already set.
      <h3>Keep order in 200 channels</h3>
      Eight named zones, names with 14 letters instead of 6, scanning inside one zone, and a way to skip a busy channel. You set up zones and long names in CHIRP with a <a href="docs/guide.md#chirp">small module</a>.
    </td>
    <td width="50%"><img src="docs/images/computer-animations.gif" alt="The six animations for reading and writing with a computer"></td>
  </tr>
</table>

<p align="center"><img src="docs/images/screens.png" alt="Everyday screens of RT95-Open"></p>

### Stock and RT95-Open

| | Stock LCD V1.41 | RT95-Open |
|---|:---:|:---:|
| Channel names | 6 letters | **14 letters** |
| Zones | no | **8, with names** |
| Spectrum and waterfall | no | **yes** |
| Finds the CTCSS tone or DCS code of a signal | you start a scan by hand | **by itself** |
| Color styles | no | **9, and your own** |
| Start-up | text | **10 animations, your callsign** |
| Key beeps, start-up and transfer sounds | one volume | **each on or off** |
| Transmit guard outside the ham bands | no | **if you want it** |
| Channels, menus, VOX, dual watch, scan | yes | **yes, as before** |

Almost everything else works as before. Three differences: with zones on, the DIR key changes the zone. Long names use the space of the 5-tone entries 1 to 99. And the NOAA weather channels and everything below 137 MHz can't transmit. How each thing works is in the [guide](docs/guide.md).

## Is my radio supported?

| | |
|---|---|
| **Radio** | Retevis RT95 **VOX** |
| **Serial number** | Starts with **2101 or higher**. It's on the label. Retevis lists its firmware for radios from 2021 to 2023. From 2024 on, one radio was tried so far: it starts and receives. |
| **Versions** | LCD CPU **V1.11** and RF CPU **V1.11** ([how to look](docs/guide.md#is-my-radio-supported)) |
| **Computer** | Windows 10 or 11, and the RT95 programming cable |

> [!CAUTION]
> **Below 2101: stop.** Those radios have other hardware, and Retevis's newer firmware is reported to break them for good. AnyTone AT-778UV, CRT Micron and other look-alikes are not supported either.

## Install

<p align="center"><img src="docs/images/app.png" alt="RT95 Flasher, the Windows app that installs the firmware"></p>

1. Save your channels with the software you use.
2. Download **[RT95-Flasher.exe](../../raw/main/download/RT95-Flasher.exe)** and start it. There is nothing to install, and it works without the internet.
3. Get the three stock files that the app asks for from Retevis. It has a button for the page, and finds them by itself.
4. Pick your animations and sounds, and let the app check the radio.
5. Unplug the power, hold **P1** and the big **knob**, plug it back in, and press **Write**. About 15 to 20 seconds later it's done.

Not happy? The same app puts Retevis's own firmware back. That normally works even if the radio doesn't start. Your channels stay. All steps with their details are in the [guide](docs/guide.md#install).

## Questions

<details><summary><b>Can this break my radio?</b></summary><br>
It can happen with any firmware. The app writes only the front panel and never the radio's own update program, so stock can normally be written back. It checks the model of the radio unless you skip that step, checks every file by its fingerprint, and asks before the one step where people can go wrong. Still, you do this at your own risk. Please read the <a href="DISCLAIMER.md">disclaimer</a>.
</details>
<details><summary><b>Why does Windows warn me?</b></summary><br>
The program isn't signed, because a certificate costs money every year. The <a href="download/README.md">download page</a> lists the SHA-256 of the file, so you can check that you have the real one. You can also read the code and build it yourself.
</details>
<details><summary><b>Why do I have to download files from Retevis?</b></summary><br>
Their firmware is theirs, so it can't be handed out here. RT95-Open is only the new part, and the app joins the two on your computer.
</details>
<details><summary><b>Does it unlock more frequencies?</b></summary><br>
No. The bands stay as they are on your radio. What you may transmit on depends on your licence and your country.
</details>
<details><summary><b>Does CHIRP still work?</b></summary><br>
Yes. CHIRP reads and writes the radio as before. With the <a href="docs/guide.md#chirp">module for CHIRP</a> you can also edit zones, long names and colors.
</details>
<details><summary><b>Does the app send anything about me?</b></summary><br>
Nothing at all. See <a href="PRIVACY.md">privacy</a>.
</details>

## Help it grow

**Got an RT95 VOX?** A short [report from your radio](../../issues/new/choose) helps more than anything else, also when everything just works. Ideas, translations and code are welcome too: see [contributing](CONTRIBUTING.md). A star helps other owners find this page.

## The small print

- Licence: [MIT](LICENSE). The CHIRP module is GPL-3.0-or-later, the fonts are under the SIL Open Font License. Details and thanks, above all to MM9PDY, muurk and the CHIRP project: [NOTICE](NOTICE.md).
- [Disclaimer and safety](DISCLAIMER.md) · [Privacy](PRIVACY.md) · [Security](SECURITY.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Changelog](CHANGELOG.md) · [Hardware notes](docs/hardware.md)
- An independent project, not made, approved or supported by Retevis. Pictures of the radio's screen were recorded from the real firmware running in an emulator.
