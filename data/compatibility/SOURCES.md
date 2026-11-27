# Font controls

| Control | Input or derivation | SHA-256 of bundled font |
| --- | --- | --- |
| B | `portable-regular-inputs/madina.otf` from the DigitalKhatt `fonts-v0.1.0` portable regular inputs | `9853e6c1eeba83cfb2303eba5c59a0533906e4d1b47b9cb94798801dc6d78f1c` |
| B1 | `LiquidMushafCFF1.otf`, derived from B with fontTools 4.66.1 | `264a366fb323afe4b64379003ef4e3b7687f8550a26eb8c3640adb9fa9c5ca09` |
| C | `LiquidMushafRegular.ttf`, derived from the original New Madina variable TTF at its default weight of 400 with fontTools 4.66.1 | `b46cbae4d9c08902c2f03feb2ccb6512a793f1151de53b091dabdf865d4d8aee` |
| D | `Amiri-1.003/AmiriQuran.ttf` from Amiri 1.003 | `e2a47644762d16bdfb6d33e0d8db8c6ff30beae84150ef5a705316bbd829455c` |

The DigitalKhatt archive is `portable-regular-inputs.zip`, SHA-256 `40224a49511a922a3f04934711e75b1042d828d7658efee43db4a1843c6953b4`. Its `inputs.json` records the upstream source and exporter revisions. Its New Madina license is identical to the project's copy. [DigitalKhatt release](https://github.com/DigitalKhatt/typesetting/releases/tag/fonts-v0.1.0) · [New Madina OFL](../New-Madina-OFL.txt)

The Amiri archive is `Amiri-1.003.zip`, SHA-256 `81af0aff7d2086d8af24cea7202f7546130997982534691373485cd96744d05e`. The font and its OFL come unchanged from this archive. [Amiri release](https://github.com/aliftype/amiri/releases/tag/1.003) · [Amiri OFL](Amiri-OFL.txt)

Run `python build/make_compatibility_fonts.py` from the repository root to regenerate B1 and C. Both derivatives retain the original copyright and OFL notices and use distinct font family and PostScript names. Neither bundled upstream copyright header designates a Reserved Font Name. The unmodified DigitalKhatt and Amiri controls retain their upstream names and licences.
