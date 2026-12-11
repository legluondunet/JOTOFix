//! Optional single-session diagnostic log, shared by installer and child engine.
use std::env;
use std::fs::{self, File, OpenOptions};
use std::io::{self, Read, Write};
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

fn pump(mut reader: impl Read, stderr: bool) -> io::Result<()> {
    let mut buffer = [0u8; 8192];
    loop {
        let n = reader.read(&mut buffer)?;
        if n == 0 { return Ok(()); }
        let bytes = &buffer[..n];
        append(bytes);
        // Keep the terminal output as well, even when logging is enabled.
        if stderr {
            let mut out = io::stderr().lock();
            let _ = out.write_all(bytes).and_then(|_| out.flush());
        } else {
            let mut out = io::stdout().lock();
            let _ = out.write_all(bytes).and_then(|_| out.flush());
        }
    }
}

pub fn run_engine(command: &mut Command) -> io::Result<ExitStatus> {
    if !enabled() { return command.status(); }
    let mut child = command.stdout(Stdio::piped()).stderr(Stdio::piped()).spawn()?;
    let stdout = child.stdout.take().unwrap();
    let stderr = child.stderr.take().unwrap();
    // Drain both streams concurrently so a full pipe cannot block the engine.
    let a = std::thread::spawn(move || pump(stdout, false));
    let b = std::thread::spawn(move || pump(stderr, true));
    let status = child.wait();
    let first = a.join().map_err(|_| io::Error::new(io::ErrorKind::Other, "stdout log thread failed"))?;
    let second = b.join().map_err(|_| io::Error::new(io::ErrorKind::Other, "stderr log thread failed"))?;
    first?;
    second?;
    status
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn log_defaults_and_settings() {
        assert_eq!(log_setting("[scummvm]\nLog=1\n").unwrap(), None);
        assert_eq!(log_setting("[JOTOFix]\nLog=0\n").unwrap(), Some(false));
        assert_eq!(log_setting("[JOTOFix]\nLog=1\n").unwrap(), Some(true));
        assert!(log_setting("[JOTOFix]\nLog=invalid\n").is_err());
    }
}
