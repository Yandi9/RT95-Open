# Disclaimer and safety

Please read this page before you put RT95-Open on a radio. It is information, not legal advice.

## No warranty

RT95-Open and RT95 Flasher come free of charge and **as is**, without any warranty. The full terms are in [LICENSE](LICENSE). You use them at your own risk. The authors are not liable for a radio that stops working, for lost settings or channels, for interference, or for any other damage, as far as the law allows.

## Flashing can leave a radio that does not start

- The app writes only the front panel (the "LCD" processor). It never writes the radio's own update program, so stock firmware can normally be written back. That is the way out, not a promise.
- **Never use this on a radio with a serial number below 2101.** First-revision radios have other hardware. Retevis's newer firmware, which this is built on, is reported to break them for good, and there is no stock firmware to bring them back.
- Retevis lists that firmware for serial numbers 2101 to 2312. Later radios are another revision. Only one of them has been tried so far.
- Changing a radio's firmware can end the maker's warranty. Ask your seller if that matters to you.
- Use a steady power supply and do not touch the radio, its power or the cable while it writes.

## You are responsible for what you transmit

- **You need a licence.** In nearly every country you may transmit on amateur bands only with an amateur licence, and on other bands only with the licence and the approved equipment for them.
- Radios that were approved for a service were approved with the maker's firmware. With changed firmware, that approval may no longer hold. In the United States, equipment for services such as GMRS, MURS or business radio has to be certified by the FCC for them. See the FCC's [Enforcement Advisory DA 18-980](https://docs.fcc.gov/public/attachments/DA-18-980A1.pdf). Other countries have rules of their own.
- RT95-Open does not widen the bands the radio can transmit on. It adds a *transmit guard* that can hold back transmissions outside the amateur bands. The guard is off unless you turn it on. It takes 144-148 and 420-450 MHz as amateur bands, which may be more than your country allows. It does not replace knowing your rules.
- It does not transmit on the NOAA weather channels or below 137 MHz, except on the radio's own test screen.
- **Before your first transmission**, check the frequency and the power on a dummy load.
- Do not rely on this firmware for emergencies or where somebody's safety depends on it.

## Listening

In some places it is not allowed to listen to certain services, or to pass on what you hear. Check the rules where you live before you use the search and the spectrum.

## Not from Retevis

This is an independent project. It is not made, checked, approved or supported by Retevis, by CHIRP or by anyone else named here. "Retevis", "RT95", "CHIRP", "Windows" and other names belong to their owners. They are used only to say what this software works with.

**No Retevis firmware file is in this project.** You get it from Retevis, under their terms. Two small things come from it: the 256 bytes that each patch replaces, so that the right file can be recognised, and the notes of seven of the radio's own sounds, so that the app can play them to you. Without Retevis's file, a patch is of no use.

If you hold rights in something here and think it should not be, please [open an issue](../../issues) and it will be looked at quickly.
