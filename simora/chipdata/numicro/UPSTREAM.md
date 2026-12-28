# NuMicro pin data

`M031.json`: which pin can carry which signal, with its number in SYS_GPx_MFPL/H, a compact extract of
[OpenNuvoton/m031bsp](https://github.com/OpenNuvoton/m031bsp) `Library/StdDriver/inc/sys.h`, revision
ccc1db4451934a53a210043de1461e5fdaae91af. Licence: Apache-2.0. Read by `simora/numicro.py`;
`python -m simora.numicro --import <folder of the package>` writes it again. The external bus (EBI) is left out.

`parts.json`: how many of each unit a part has, and its pins; facts read out of Nuvoton's M031/M032 Technical Reference Manual, Rev 2.02 (chapters 3.2 and 4.1), which is not
in this repository: `python -m simora.numicro --import-parts <pdftotext -layout of it>`. The number of pins in both chapters has to agree.
