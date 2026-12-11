//! Runtime selection without loading any compatibility engine.

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Host {
    Windows,
    Wine,
    Other,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Backend {
    Otvdm,
    WineWin16,
    Unsupported,
}

pub fn backend(host: Host) -> Backend {
    match host {
        Host::Windows => Backend::Otvdm,
        Host::Wine => Backend::WineWin16,
        Host::Other => Backend::Unsupported,
    }
}

#[cfg(windows)]
pub fn detect() -> Host {
    use std::ffi::{c_char, c_void};
    #[link(name = "kernel32")]
    extern "system" {
        fn GetModuleHandleA(name: *const c_char) -> *mut c_void;
        fn GetProcAddress(module: *mut c_void, name: *const c_char) -> *mut c_void;
    }

    // ntdll is already mapped in a Windows process. Only check for the
    // Wine-specific export; never load another library or call that export.
    let wine = unsafe {
        let ntdll = GetModuleHandleA(b"ntdll.dll\0".as_ptr().cast());
        !ntdll.is_null() && !GetProcAddress(ntdll, b"wine_get_version\0".as_ptr().cast()).is_null()
    };
    if wine { Host::Wine } else { Host::Windows }
}

#[cfg(not(windows))]
pub fn detect() -> Host {
    Host::Other
}

pub fn report() {
    let host = detect();
    let selected = backend(host);
    println!("host={}", match host {
        Host::Windows => "windows",
        Host::Wine => "wine",
        Host::Other => "unsupported_native",
    });
    println!("process_bits={}", usize::BITS);
    println!("win16_backend={}", match selected {
        Backend::Otvdm => "otvdm",
        Backend::WineWin16 => "wine",
        Backend::Unsupported => "unsupported",
    });
    println!("otvdm_required={}", u8::from(selected == Backend::Otvdm));
    println!("otvdm_embedded=0");
    println!("backend_ready=0");
    println!("game_launch_implemented=0");
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn native_windows_selects_otvdm() {
        assert_eq!(backend(Host::Windows), Backend::Otvdm);
    }
    #[test]
    fn wine_never_selects_otvdm() {
        assert_eq!(backend(Host::Wine), Backend::WineWin16);
    }
    #[test]
    fn native_non_windows_is_not_a_release_backend() {
        assert_eq!(backend(Host::Other), Backend::Unsupported);
    }
}
