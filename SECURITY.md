# Security

## Reporting a problem

Found something that could damage a radio, transmit when it should not, or harm a computer? Please report it privately: open the **Security** tab of this repository and choose **Report a vulnerability**. If you don't see that button, open an issue that says only that you have a security report, without the details.

Useful in a report: the version, what you did, what happened, and the serial number's first four digits. Please leave out your callsign, your full serial number and your channel files.

This is a hobby project, so there is no guaranteed answer time. Reports about unwanted transmissions and damaged radios come first.

## Which versions

Only the newest version gets fixes.

## Is this download the real one?

- Get RT95 Flasher only from this repository: the [download folder](download/README.md) or its [releases](../../releases).
- The program is not signed, because a certificate costs money every year. So Windows may show "Windows protected your PC".
- The [download page](download/README.md) lists the SHA-256 of each file. To check yours, open PowerShell in the folder and run `Get-FileHash RT95-Flasher.exe`.

## What the app will not do

- Write anything but a front-panel image that matches the SHA-256 in its patch. Open only patch files from this repository.
- Write to the main board.
- Write to the radio's memory outside the one block with the sound settings.
- Use the internet.
