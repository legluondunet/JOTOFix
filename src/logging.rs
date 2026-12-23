//! Optional single-session diagnostic log, shared by installer and child engine.
use std::env;
use std::fs::{self, File, OpenOptions};
use std::io::{self, BufRead, BufReader, Read, Write};
use std::path::Path;
use std::process::{Command, ExitStatus, Stdio};
use std::sync::Mutex;

static LOG: Mutex<Option<File>> = Mutex::new(None);

fn log_setting(text: &str) -> io::Result<Option<bool>> {
    let mut section = false;
    let mut setting = None;
    for line in text.lines() {
        let line = line.trim();
        if line.starts_with('[') && line.ends_with(']') {
            section = line[1..line.len()-1].trim().eq_ignore_ascii_case("JOTOFix");
        } else if section {
            if let Some((key, value)) = line.split_once('=') {
                if key.trim().eq_ignore_ascii_case("Log") {
                    setting = Some(match value.trim() {
                        "0" => false, "1" => true,
                        _ => return Err(io::Error::new(io::ErrorKind::InvalidData,
                            "JOTOFix.ini: Log must be 0 or 1")),
                    });
                }
            }
        }
    }
    Ok(setting)
}

fn settings(path: &Path) -> io::Result<bool> {
    let existing = match fs::read_to_string(path) {
        Ok(text) => text,
        Err(e) if e.kind() == io::ErrorKind::NotFound => {
            OpenOptions::new().write(true).create_new(true).open(path)?
                .write_all(b"[JOTOFix]\nLog=0\n")?;
            return Ok(false);
        }
        Err(e) => return Err(e),
    };
    if let Some(value) = log_setting(&existing)? {
        return Ok(value);
    }
    // Preserve the old engine INI and any user settings during the transition.
    // Append a new section; our parser uses the last occurrence of Log.
    OpenOptions::new().append(true).open(path)?
        .write_all(b"\n[JOTOFix]\nLog=0\n")?;
    Ok(false)
}

pub fn init(force: bool) -> io::Result<()> {
    let exe = env::current_exe()?;
    let root = exe.parent().ok_or_else(|| io::Error::new(io::ErrorKind::NotFound,
        "Executable directory missing"))?;
    let enabled = settings(&root.join("JOTOFix.ini"))? || force;
    if enabled {
        let path = root.join("JOTOFix.log");
        let file = File::create(&path)?;
        *LOG.lock().unwrap() = Some(file);
        line(false, &format!("JOTOFix {} revision={}", env!("CARGO_PKG_VERSION"),
            option_env!("JOTOFIX_BUILD_REVISION").unwrap_or("local")));
        line(false, &format!("log_path={}", path.display()));
        line(false, &format!("session_start_unix={}", std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_secs()));
    }
    Ok(())
}

pub fn enabled() -> bool { LOG.lock().unwrap().is_some() }

fn append(bytes: &[u8]) {
    let mut guard = LOG.lock().unwrap();
    if let Some(file) = guard.as_mut() {
        if let Err(e) = file.write_all(bytes).and_then(|_| file.flush()) {
            std::eprintln!("JOTOFix log write failed: {e}");
            *guard = None;
        }
    }
}

pub fn line(stderr: bool, message: &str) {
    if stderr { std::eprintln!("{message}"); }
    else { std::println!("{message}"); }
    let mut bytes = message.as_bytes().to_vec();
    bytes.push(b'\n');
    append(&bytes);
}

// Keep the full diagnostic stream in JOTOFix.log. Only known informational
// traces and validated harmless conditions are omitted from the player console.
// Unknown warnings, unsupported operations, and errors always remain visible.
fn quiet_console_line(bytes: &[u8]) -> bool {
    let line = match std::str::from_utf8(bytes) {
        Ok(line) => line.trim_end_matches(&['\r', '\n'][..]),
        Err(_) => return false,
    };
    // The original save script queries W1OH3, but map node W1O has only
    // two hotspots. The warning uses zero-based indices; MapNav safely returns
    // 0 for this absent hotspot. FileIO writeString status 0 is kErrorNone.
    // These are exact matches: other indices or write errors stay visible.
    if matches!(line,
        "WARNING: MapNavigatorXObj::m_getHidden: Invalid hotspot index 2 for node 140!" |
        "WARNING: Builtin 'writeString' dropping return value: 0!" |
        "WARNING: STUB: loadConfig(): Movie bit depth is 8, but set to 32!" |
        "WARNING: JOTO audio stream started!" |
        "JOTOFix UI cursor: original game image") {
        return true;
    }
    if let Some(number) = line.strip_prefix("WARNING: Script ")
        .and_then(|s| s.strip_suffix(" is unused!")) {
        return number.parse::<u32>().is_ok();
    }
    if line.starts_with("JOTOFix UI font: ") {
        // A missing/unusable system font is still worth reporting.
        return !line.ends_with("builtin fallback");
    }
    [
        "JOTOFix cast probe: ",
        "JOTOFix About: ",
        "WARNING: JOTO audio driver=",
        "WARNING: JOTO nav startMovie begin movie=",
        "WARNING: JOTO nav startMovie dispatch returned movie=",
        "WARNING: Builtin 'duplicate' dropping return value: ",
        "WARNING: Builtin 'play' dropping return value: ",
        "WARNING: Builtin 'quit' dropping return value: ",
    ].iter().any(|prefix| line.starts_with(*prefix))
}

fn pump(reader: impl Read, stderr: bool) -> io::Result<usize> {
    let mut reader = BufReader::new(reader);
    let mut bytes = Vec::new();
    let mut quiet = 0;
    loop {
        bytes.clear();
        if reader.read_until(b'\n', &mut bytes)? == 0 { return Ok(quiet); }
        append(&bytes);
        if quiet_console_line(&bytes) {
            quiet += 1;
            continue;
        }
        if stderr {
            let mut out = io::stderr().lock();
            let _ = out.write_all(&bytes).and_then(|_| out.flush());
        } else {
            let mut out = io::stdout().lock();
            let _ = out.write_all(&bytes).and_then(|_| out.flush());
        }
    }
}

pub fn run_engine(command: &mut Command) -> io::Result<ExitStatus> {
    // Filter the player console even with Log=0. When Log=1, every byte
    // remains in the file, including lines omitted from the terminal.
    let mut child = command.stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()?;
    let stdout = child.stdout.take().unwrap();
    let stderr = child.stderr.take().unwrap();
    // Drain both streams concurrently so a full pipe cannot block the engine.
    let a = std::thread::spawn(move || pump(stdout, false));
    let b = std::thread::spawn(move || pump(stderr, true));
    let status = child.wait();
    let first = a.join().map_err(|_| io::Error::new(io::ErrorKind::Other, "stdout log thread failed"))?;
    let second = b.join().map_err(|_| io::Error::new(io::ErrorKind::Other, "stderr log thread failed"))?;
    let quiet = first? + second?;
    if quiet > 0 {
        let detail = if enabled() { "full details in JOTOFix.log" } else { "use --log for full details" };
        line(false, &format!("JOTOFix: {quiet} routine diagnostic lines omitted from console ({detail})"));
    }
    status
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn terminal_only_filters_known_diagnostics() {
        for benign in [
            "WARNING: Script 35 is unused!\r\n",
            "WARNING: MapNavigatorXObj::m_getHidden: Invalid hotspot index 2 for node 140!\r\n",
            "WARNING: Builtin 'writeString' dropping return value: 0!\n",
            "WARNING: STUB: loadConfig(): Movie bit depth is 8, but set to 32!\n",
            "JOTOFix cast probe: member 97.type is empty\r\n",
            "WARNING: JOTO nav startMovie dispatch returned movie=cipher\\navigate.dxr!\n",
            "WARNING: Builtin 'quit' dropping return value: <Void>!\n",
            "JOTOFix UI cursor: original game image\n",
        ] {
            assert!(quiet_console_line(benign.as_bytes()), "{benign}");
        }
        for significant in [
            "WARNING: Lingo::getObjectProp(): member 97 not found, but within cast ID range (property media)!\n",
            "WARNING: MapNavigatorXObj::m_getHidden: Invalid hotspot index 2 for node 139!\n",
            "WARNING: MapNavigatorXObj::m_getHidden: Invalid hotspot index 3 for node 140!\n",
            "WARNING: MapNavigatorXObj::m_getHidden: Invalid node index 140!\n",
            "WARNING: Builtin 'writeString' dropping return value: -36!\n",
            "WARNING: Builtin 'writeString' dropping return value: -38!\n",
            "JOTOFix save: transaction file=sample.txt bytes=1632 result=incomplete (not written)\n",
            "WARNING: CastMember::setField(): CastMember info for 2341 not found!\n",
            "WARNING: registerEvent: Unhandled event (null)!\n",
            "WARNING: JOTO nav missing initNavigation: navigate.dxr!\n",
            "WARNING: JOTO audio stream open failed: WASAPI!\n",
            "JOTOFix UI font: builtin fallback\n",
            "JOTOFix UI cursor: fallback (no game image yet)\n",
            "WARNING: STUB: loadConfig(): Movie bit depth is 16, but set to 32!\n",
            "Builtin 'getAt' did not return value!\n",
        ] {
            assert!(!quiet_console_line(significant.as_bytes()), "{significant}");
        }
        assert!(!quiet_console_line(&[0xff, 0x0a]));
    }

    #[test]
    fn log_defaults_and_settings() {
        assert_eq!(log_setting("[scummvm]\nLog=1\n").unwrap(), None);
        assert_eq!(log_setting("[JOTOFix]\nLog=0\n").unwrap(), Some(false));
        assert_eq!(log_setting("[JOTOFix]\nLog=1\n").unwrap(), Some(true));
        assert!(log_setting("[JOTOFix]\nLog=invalid\n").is_err());
    }
}

