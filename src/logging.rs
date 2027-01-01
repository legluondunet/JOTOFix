//! Separate installation and runtime logs. The parent drains the child engine.
use std::fs::{self, File, OpenOptions};
use std::io::{self, BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use std::process::{Command, ExitStatus, Stdio};
use std::sync::Mutex;

static LOG: Mutex<Option<File>> = Mutex::new(None);

fn log_setting(text: &str) -> io::Result<Option<bool>> {
    let mut section = false;
    let mut setting = None;
    for line in text.trim_start_matches('\u{feff}').lines() {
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

pub(crate) struct Session {
    root: PathBuf,
    configured: bool,
    forced: bool,
    start: Duration,
}

impl Session {
    pub fn new(root: PathBuf, forced: bool) -> io::Result<Self> {
        let configured = settings(&root.join("JOTOFix.ini"))?;
        let start = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default();
        Ok(Self { root, configured, forced, start })
    }

    pub fn installer(&self, action: &str) -> io::Result<()> {
        self.open("JOTOFix_installer.log", action)
    }

    pub fn runtime(&self, action: &str) -> io::Result<()> {
        if self.configured || self.forced {
            self.open("JOTOFix.log", action)?;
        }
        Ok(())
    }

    fn open(&self, filename: &str, action: &str) -> io::Result<()> {
        let path = self.root.join(filename);
        // Never follow a stale link or truncate a hard-linked target. Only
        // replace the named log, and only when this phase actually runs.
        match fs::symlink_metadata(&path) {
            Ok(meta) if meta.is_file() => fs::remove_file(&path)?,
            Ok(_) => return Err(io::Error::new(io::ErrorKind::InvalidInput,
                format!("Expected a regular log file: {filename}"))),
            Err(e) if e.kind() == io::ErrorKind::NotFound => {}
            Err(e) => return Err(e),
        }
        let file = OpenOptions::new().create_new(true).write(true).open(&path)?;
        *LOG.lock().unwrap() = Some(file);
        detail(&format!("JOTOFix {} revision={}", env!("CARGO_PKG_VERSION"),
            option_env!("JOTOFIX_BUILD_REVISION").unwrap_or("local")));
        detail(&format!("session_start_unix={}\nsession_id={}-{}",
            self.start.as_secs(), self.start.as_nanos(), std::process::id()));
        detail(&format!("action={action}\nlog_setting={}\nlog_override={}",
            u8::from(self.configured), u8::from(self.forced)));
        crate::environment::write();
        Ok(())
    }
}

// End the install phase before any runtime diagnostics, including verification.
// With Log=0 this also leaves the engine's output disconnected from the file.
pub fn finish(code: u8) {
    if let Some(mut file) = LOG.lock().unwrap().take() {
        if let Err(e) = writeln!(file, "exit_code={code}").and_then(|_| file.flush()) {
            std::eprintln!("JOTOFix log write failed: {e}");
        }
    }
}

// Metadata belongs only in the log. Keep stdout machine-readable for tools
// that pipe --inspect-iso and --inspect-imports into inventory files.
pub(crate) fn detail(message: &str) {
    append(format!("{message}\n").as_bytes());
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
    detail(message);
}

// Keep the full diagnostic stream in JOTOFix.log. Only known informational
// traces and validated harmless conditions are omitted from the player console.
// Unknown warnings, unsupported operations, and errors always remain visible.
fn quiet_console_line(bytes: &[u8]) -> bool {
    let line = match std::str::from_utf8(bytes) {
        Ok(line) => line.trim_end_matches(&['\r', '\n'][..]),
        Err(_) => return false,
    };
    if matches!(line,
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
            "WARNING: MapNavigatorXObj::m_getHidden: Invalid hotspot index 2 for node 140!\n",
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
    fn first_run_closes_installer_before_optional_runtime_logging() {
        let id = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
        let root = std::env::temp_dir().join(format!("jotofix-logs-{}-{id}", std::process::id()));
        fs::create_dir(&root).unwrap();
        let runtime = root.join("JOTOFix.log");
        for configured in [false, true] {
            if configured {
                fs::write(root.join("JOTOFix.ini"), "[JOTOFix]\nLog=1\n").unwrap();
            }
            let session = Session::new(root.clone(), false).unwrap();
            session.installer("automatic-install").unwrap();
            detail("installer-marker");
            finish(0);
            session.runtime("launch").unwrap();
            detail("engine-marker");
            finish(0);
            let install = fs::read_to_string(root.join("JOTOFix_installer.log")).unwrap();
            assert!(install.contains("installer-marker") && !install.contains("engine-marker"));
            assert_eq!(runtime.exists(), configured);
            if configured {
                let game = fs::read_to_string(&runtime).unwrap();
                assert!(game.contains("engine-marker") && !game.contains("installer-marker"));
                let id = install.lines().find(|s| s.starts_with("session_id=")).unwrap();
                assert!(game.lines().any(|s| s == id));
            }
        }
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn log_defaults_and_settings() {
        assert_eq!(log_setting("[scummvm]\nLog=1\n").unwrap(), None);
        assert_eq!(log_setting("[JOTOFix]\nLog=0\n").unwrap(), Some(false));
        assert_eq!(log_setting("[JOTOFix]\nLog=1\n").unwrap(), Some(true));
        assert_eq!(log_setting("\u{feff}[jotofix]\r\nlog=1\r\n").unwrap(), Some(true));
        assert!(log_setting("[JOTOFix]\nLog=invalid\n").is_err());
    }
}

