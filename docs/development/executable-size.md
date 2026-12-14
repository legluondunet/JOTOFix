# Executable size audit

The Windows baseline e7f5ffb measured 247,421,560 bytes unstripped and
91,522,048 bytes stripped; its runtime artifact was 75,236,996 bytes.
The six embedded free engine resources total 14,274,208 bytes in the
pinned source revision a865e9a. Retain them until their use and licensing
are verified; the balance is not yet attributed to particular modules.

First measure the existing Linux build before and after stripping a copy,
including section sizes. The manual workflow already strips Linux and
reports section sizes, with Windows debug artifacts disabled by default.
No fresh build is needed for the baseline measurement. Compare section
sizes before considering size-oriented compiler options, dead-section
elimination or lossless resource packing. Keep codecs, fonts, original
icon, logging and single-executable behavior intact. Any optimization
must pass the existing smoke tests and targeted gameplay regression.
