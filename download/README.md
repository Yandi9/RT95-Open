# Download

> [!CAUTION]
> **Please don't install RT95-Open or use the app right now (26 December 2026).** The first real radio that 0.7.0 was written to has had a black screen since then. Writing 0.6.0 and then Retevis's own firmware worked without errors, but **the radio still doesn't start**. The cause isn't known yet. Microsoft Defender also removed the app on that computer. This page will say when it is safe again.
>
> **Did you already flash it?** If your radio works, leave it as it is. If it doesn't, please [tell us](../../../issues/new/choose) what you see before you write anything else to it. Don't switch off your antivirus for this app.

| File | For |
|---|---|
| **[RT95-Flasher.exe](../../../raw/main/download/RT95-Flasher.exe)** | The Windows app. It has the firmware and all animations inside, and it is all you need. |
| [rt95-open-0.7.0.patch.json](../../../raw/main/download/rt95-open-0.7.0.patch.json) | Only the firmware patch, for people who use another flasher that reads this format. Right-click it and choose **Save link as**. |
| [rt95_open.py](../../../raw/main/firmware/chirp/rt95_open.py) | Optional: the module for CHIRP, for zones, long names and colors. Right-click it and choose **Save link as**. |

Read [Is my radio supported?](../docs/guide.md#is-my-radio-supported) before you use them. **Never on a radio with a serial number below 2101.**

## Check your file

Open PowerShell in your download folder, run the line below, and compare it with the list.

    Get-FileHash RT95-Flasher.exe

```
e72de8ff2d42ff2792ce48eb226aa6bb84a3b6e5a38fca01b5225e3d7dab0364  RT95-Flasher.exe
2e3d5214e4e6c8a0b759c32b7352bd30599a35e6bd71c28c18249921d45348e7  rt95-open-0.7.0.patch.json
```

The app is version 1.2.0 with RT95-Open 0.7.0, built from the source in this repository. GitHub builds and tests the same source on every change: see [Actions](../../../actions). It is not signed, so Windows may ask before it starts it: **More info > Run anyway**. By downloading you accept the [licence](../LICENSE) and the [disclaimer](../DISCLAIMER.md).
