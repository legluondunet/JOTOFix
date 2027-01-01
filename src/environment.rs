//! Passive diagnostics. Only called for an open log. Never enumerate the
//! process environment or collect host names, device serials or account IDs.
use std::{env, thread};

fn record(key: &str, value: impl std::fmt::Display) {
    let text = value.to_string();
    let value = text.trim();
    let safe = if value.is_empty() || value.len() > 256 || value.chars().any(char::is_control) {
        "unavailable"
    } else {
        value
    };
    crate::logging::detail(&format!("{key}={safe}"));
}

macro_rules! field {
    ($key:expr, $value:expr $(,)?) => { super::record($key, $value) };
}

#[cfg(windows)]
mod windows;
#[cfg(target_os = "linux")]
mod linux;

// Accept labels such as "KDE", "GNOME:GNOME", and "fr_FR.UTF-8".
// Arbitrary environment values (especially file paths) must stay private.
fn label(value: &str) -> Option<&str> {
    let value = value.trim();
    (!value.is_empty() && value.len() <= 96 && value.bytes().all(|b|
        b.is_ascii_alphanumeric() || b" ._:-+".contains(&b))).then_some(value)
}

fn env_label(name: &str) -> Option<String> {
    env::var(name).ok().and_then(|s| label(&s).map(str::to_owned))
}

pub(crate) fn write() {
    crate::logging::detail("[environment]");
    record("os", env::consts::OS);
    record("arch", env::consts::ARCH);
    record("process_bits", usize::BITS);
    if let Ok(count) = thread::available_parallelism() {
        record("logical_cpus_available", count);
    }
    #[cfg(windows)]
    windows::write();
    #[cfg(target_os = "linux")]
    linux::write();
    for (name, key) in [("XDG_CURRENT_DESKTOP", "desktop"), ("XDG_SESSION_TYPE", "session_type")] {
        if let Some(value) = env_label(name) {
            record(key, value);
        }
    }
    crate::logging::detail("[events]");
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_short_environment_labels_are_logged() {
        for s in ["KDE", "fr_FR.UTF-8", "GNOME:GNOME", "wayland"] {
            assert_eq!(label(s), Some(s));
        }
        for s in ["/home/user", "C:\\Users\\user", "one\ntwo", "name@example", ""] {
            assert_eq!(label(s), None);
        }
    }
}
