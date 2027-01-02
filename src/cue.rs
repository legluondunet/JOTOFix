//! Locate one data track without opening any files mentioned by the cue sheet.
use crate::sector::Mode;
use std::io;

#[derive(Debug)]
pub(crate) struct Track {
    pub(crate) file_name: String,
    pub(crate) mode: Mode,
    pub(crate) first_sector: u64,
    pub(crate) end_sector: Option<u64>, // Exclusive, in the same file as first_sector.
}

fn invalid(message: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, format!("Invalid CUE: {message}"))
}

fn file_name(args: &str, data: bool) -> Option<&str> {
    let (name, kind) = args.rsplit_once(char::is_whitespace)?;
    let name = name.trim_end();
    let name = if let Some(quoted) = name.strip_prefix('"') {
        quoted.strip_suffix('"')?
    } else if name.contains(char::is_whitespace) {
        return None;
    } else {
        name
    };
    // Apply the same basename restrictions on Windows and Unix, including
    // drive-relative paths, alternate streams and DOS device names.
    let (stem, ext) = name.rsplit_once('.')?;
    if stem.is_empty()
        || name.trim() != name
        || name.contains(char::is_control)
        || name.contains(['/', '\\', ':', '"', '<', '>', '|', '?', '*'])
    {
        return None;
    }
    let device = stem.split('.').next()?.trim_end().to_ascii_uppercase();
    let port = device.strip_prefix("COM").or_else(|| device.strip_prefix("LPT"));
    if matches!(device.as_str(), "CON" | "NUL" | "AUX" | "PRN" | "CONIN$" | "CONOUT$")
        || port.is_some_and(|s| s.chars().count() == 1 && "0123456789¹²³".contains(s))
    {
        return None;
    }
    let bin = kind.eq_ignore_ascii_case("BINARY") && ext.eq_ignore_ascii_case("bin");
    let wave = kind.eq_ignore_ascii_case("WAVE") && ext.eq_ignore_ascii_case("wav");
    (bin || (!data && wave)).then_some(name)
}

fn pair(s: &str) -> Option<u64> {
    if s.len() != 2 || !s.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    s.parse().ok()
}

fn sector(time: &str) -> Option<u64> {
    let (m, rest) = time.split_once(':')?;
    let (s, f) = rest.split_once(':')?;
    let (m, s, f) = (pair(m)?, pair(s)?, pair(f)?);
    (s < 60 && f < 75).then_some((m * 60 + s) * 75 + f)
}

pub(crate) fn parse(text: &str) -> io::Result<Track> {
    #[derive(Clone, Copy)]
    enum State {
        Start,
        File,
        TrackStart,
        VirtualGap,
        StoredGap,
        Indexed,
    }
    use State::*;

    let mut state = Start;
    let mut files: Vec<&str> = Vec::new();
    let mut number = 0;
    let mut last_sector = None;
    let mut data = None;
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    for (i, line) in text.lines().enumerate() {
        let line = line.trim();
        if line.is_empty() {
            continue;
        }
        let (command, args) = line.split_once(char::is_whitespace).unwrap_or((line, ""));
        let args = args.trim();
        let bad_line = || invalid(&format!("unexpected or malformed line {}", i + 1));
        match (command.to_ascii_uppercase().as_str(), state) {
            ("REM" | "TITLE" | "PERFORMER" | "SONGWRITER" | "FLAGS" | "ISRC", _) => continue,
            ("CATALOG", Start) if args.len() == 13 && args.bytes().all(|b| b.is_ascii_digit()) => {
                continue;
            }
            ("FILE", Start | Indexed) => {
                let name = file_name(args, files.is_empty()).ok_or_else(bad_line)?;
                if files.iter().any(|old| old.eq_ignore_ascii_case(name)) {
                    return Err(invalid("repeated FILE"));
                }
                files.push(name);
                last_sector = None;
                state = File;
            }
            ("TRACK", File | Indexed) => {
                let (n, kind) = args.split_once(char::is_whitespace).ok_or_else(bad_line)?;
                number += 1;
                if pair(n) != Some(number) {
                    return Err(invalid("tracks must start at 01 and be consecutive"));
                }
                let kind = kind.trim().to_ascii_uppercase();
                if number == 1 {
                    let mode = match kind.as_str() {
                        "MODE1/2352" => Mode::Mode1Raw,
                        "MODE2/2352" => Mode::Mode2Raw,
                        "MODE1/2048" => Mode::Mode1,
                        _ => return Err(invalid("unsupported data track mode")),
                    };
                    data = Some(Track {
                        file_name: files[0].to_owned(),
                        mode,
                        first_sector: 0,
                        end_sector: None,
                    });
                } else if kind != "AUDIO" {
                    return Err(invalid("only AUDIO tracks may follow track 01"));
                }
                state = TrackStart;
            }
            ("PREGAP", TrackStart) => {
                // A virtual pregap occupies no space in the BIN. A subsequent
                // INDEX 00, if present, still begins a stored gap.
                sector(args).ok_or_else(bad_line)?;
                state = VirtualGap;
            }
            ("INDEX", TrackStart | VirtualGap | StoredGap) => {
                let (n, time) = args.split_once(char::is_whitespace).ok_or_else(bad_line)?;
                let pos = sector(time.trim()).ok_or_else(bad_line)?;
                if last_sector.is_some_and(|prev| pos <= prev) {
                    return Err(invalid("indexes must increase within each file"));
                }
                last_sector = Some(pos);
                let track = data.as_mut().ok_or_else(bad_line)?;
                // Exclude the stored pregaps of both track 01 and track 02.
                if number == 1 && n == "01" {
                    track.first_sector = pos;
                } else if number == 2 && files.len() == 1 && track.end_sector.is_none() {
                    track.end_sector = Some(pos);
                }
                state = match (n, state) {
                    ("00", TrackStart | VirtualGap) => StoredGap,
                    ("01", _) => Indexed,
                    _ => return Err(bad_line()),
                };
            }
            _ => return Err(bad_line()),
        }
    }
    if !matches!(state, Indexed) {
        return Err(invalid("expected a complete track with INDEX 01"));
    }
    data.ok_or_else(|| invalid("missing data track"))
}

#[cfg(test)]
mod tests {
    use super::*;

    const JEWELS: &str = concat!(
        "CATALOG 0000000000000\r\n",
        "FILE \"JEWELSCD.bin\" BINARY\r\n",
        "  TRACK 01 MODE1/2352\r\n",
        "    INDEX 01 00:00:00\r\n",
    );

    #[test]
    fn jewels_cd() {
        let t = parse(JEWELS).unwrap();
        assert_eq!(t.file_name, "JEWELSCD.bin");
        assert_eq!(t.mode, Mode::Mode1Raw);
        assert_eq!(t.first_sector, 0);
        assert_eq!(t.end_sector, None);
    }

    #[test]
    fn indexes_are_file_relative_and_exclude_stored_gaps() {
        let t = parse("\u{feff}rem comment\nfile \"My CD.BIN\" binary\ntrack 01 mode2/2352\n\
            index 00 00:00:00\nindex 01 00:02:00\nTRACK 02 AUDIO\nINDEX 00 01:02:03\n\
            INDEX 01 01:04:03\nTRACK 03 AUDIO\nINDEX 01 02:00:00").unwrap();
        assert_eq!(t.file_name, "My CD.BIN");
        assert_eq!(t.mode, Mode::Mode2Raw);
        assert_eq!(t.first_sector, 150);
        assert_eq!(t.end_sector, Some(62 * 75 + 3));
        let t = parse(&format!("{JEWELS}TRACK 02 AUDIO\nINDEX 01 00:10:00")).unwrap();
        assert_eq!(t.end_sector, Some(750));
    }

    #[test]
    fn separate_audio_file_does_not_limit_data() {
        let t = parse("FILE cd.bin BINARY\nTRACK 01 MODE1/2048\nINDEX 01 00:00:10\n\
            FILE audio.wav WAVE\nTRACK 02 AUDIO\nINDEX 01 00:00:00").unwrap();
        assert_eq!(t.mode, Mode::Mode1);
        assert_eq!(t.first_sector, 10);
        assert_eq!(t.end_sector, None);
    }

    #[test]
    fn virtual_pregaps_do_not_change_file_offsets() {
        let sheet = JEWELS.replace("INDEX 01", "PREGAP 00:02:00\nINDEX 01");
        let audio = "TRACK 02 AUDIO\nPREGAP 00:02:00\nINDEX 00 01:00:00\nINDEX 01 01:01:00";
        let t = parse(&format!("{sheet}{audio}")).unwrap();
        assert_eq!(t.first_sector, 0);
        assert_eq!(t.end_sector, Some(60 * 75));
        assert!(parse(&sheet.replace("00:02:00", "00:02:75")).is_err());
        assert!(parse(&sheet.replace("PREGAP", "PREGAP 00:01:00\nPREGAP")).is_err());
        assert!(parse(&format!("{sheet}{}", audio.replace("01:01:00", "00:59:74"))).is_err());
    }

    #[test]
    fn rejects_nonlocal_and_malformed_file_names() {
        for name in [
            "../cd.bin", "dir\\cd.bin", "C:cd.bin", "/cd.bin", "NUL.bin", "com¹.bin",
            "cd.bin:stream.bin", "cd\0.bin", "cd.img", "a\"b.bin", "",
        ] {
            assert!(parse(&JEWELS.replace("JEWELSCD.bin", name)).is_err(), "{name:?}");
        }
    }

    #[test]
    fn rejects_incomplete_or_ambiguous_layouts() {
        for change in ["00:60:00", "01:00:75", "00:00:0", "+1:00:00", "00:00:00 extra"] {
            assert!(parse(&JEWELS.replace("00:00:00", change)).is_err());
        }
        for tail in [
            "INDEX 01 00:00:01",
            "TRACK 02 AUDIO",
            "TRACK 02 MODE1/2352\nINDEX 01 00:02:00",
            "TRACK 03 AUDIO\nINDEX 01 00:02:00",
            "TRACK 02 AUDIO\nINDEX 01 00:00:00",
            "TRACK 02 AUDIO\nINDEX 00 00:01:00\nINDEX 01 00:00:74",
            "FILE jewelscd.BIN BINARY\nTRACK 02 AUDIO\nINDEX 01 00:00:00",
        ] {
            assert!(parse(&format!("{JEWELS}{tail}")).is_err(), "{tail}");
        }
        assert!(parse("").is_err());
        assert!(parse(&JEWELS.replace("INDEX 01", "INDEX 00")).is_err());
        assert!(parse(&JEWELS.replace("MODE1/2352", "AUDIO")).is_err());
    }
}
