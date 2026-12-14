# Original game window icon

The experimental branch reads icon resource groups (RT_GROUP_ICON) and
individual icon resources (RT_ICON) from the user's verified game/jewels.exe.
No original icon artwork is committed or redistributed; the original
executable is opened as data and never executed. The icon is decoded from
an uncompressed Windows DIB with its original transparency mask and applied
through SDL3. On Windows this also replaces the old native window-icon
setup path. The current policy is the first usable group and largest
supported image within it, or largest individual resource if no group works.

Actual game icon resource identifiers and appearance remain to be checked
against the original French v2.00 executable. Unsupported/missing icon
formats preserve the existing fallback icon instead of blocking gameplay.
The icon embedded in the distributed PE executable for File Explorer is
not changed to proprietary artwork; a locally generated shortcut icon
would be a separate feature.

Test normal launch and inspect window/taskbar icon; the log should contain
window_icon=original source=jewels.exe resource=... size=... .
