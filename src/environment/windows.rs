//! Read-only Windows diagnostics. Do not log device IDs, registry paths or
//! the contents of Steam compatibility environment variables.
use std::ffi::{c_char, c_void, CStr};
use std::mem::{size_of, size_of_val, zeroed};
use std::ptr::{null, null_mut};

#[repr(C)]
struct VersionInfo {
    size: u32,
    major: u32,
    minor: u32,
    build: u32,
    platform: u32,
    service_pack: [u16; 128],
}

#[repr(C)]
struct MemoryStatus {
    size: u32,
    load: u32,
    total_phys: u64,
    other_totals: [u64; 6],
}

#[repr(C)]
struct DisplayDevice {
    size: u32,
    name: [u16; 32],
    description: [u16; 128],
    flags: u32,
    id: [u16; 128],
    key: [u16; 128],
}

// DEVMODEW, with unused fields grouped by their Win32 storage type.
#[repr(C)]
struct DisplayMode {
    name: [u16; 32],
    spec_version: u16,
    driver_version: u16,
    size: u16,
    driver_extra: u16,
    fields: u32,
    display_union: [u32; 4],
    printer_fields: [i16; 5],
    form_name: [u16; 32],
    log_pixels: u16,
    bits_per_pixel: u32,
    width: u32,
    height: u32,
    flags: u32,
    frequency: u32,
    color_and_panning: [u32; 8],
}

// Catch accidental ABI layout changes at compile time.
const _: () = assert!(size_of::<VersionInfo>() == 276);
const _: () = assert!(size_of::<MemoryStatus>() == 64);
const _: () = assert!(size_of::<DisplayDevice>() == 840);
const _: () = assert!(size_of::<DisplayMode>() == 220);

#[link(name = "kernel32")]
extern "system" {
    fn GetModuleHandleA(name: *const u8) -> *mut c_void;
    fn GetProcAddress(module: *mut c_void, name: *const u8) -> *const c_void;
    fn GlobalMemoryStatusEx(status: *mut MemoryStatus) -> i32;
    fn GetUserDefaultLocaleName(name: *mut u16, count: i32) -> i32;
}

#[link(name = "advapi32")]
extern "system" {
    fn RegGetValueW(
        key: *mut c_void, subkey: *const u16, value: *const u16, flags: u32,
        kind: *mut u32, data: *mut c_void, bytes: *mut u32,
    ) -> i32;
}

#[link(name = "user32")]
extern "system" {
    fn EnumDisplayDevicesW(
        name: *const u16, index: u32, device: *mut DisplayDevice, flags: u32,
    ) -> i32;
    fn EnumDisplaySettingsW(name: *const u16, mode: u32, settings: *mut DisplayMode) -> i32;
}

fn text(buf: &[u16]) -> String {
    let len = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
    String::from_utf16_lossy(&buf[..len]).split_whitespace().collect::<Vec<_>>().join(" ")
}

fn version() {
    // ntdll is already loaded for the lifetime of the process. Resolve the
    // exports independently so a missing Wine extension never prevents startup.
    let dll = unsafe { GetModuleHandleA(b"ntdll.dll\0".as_ptr()) };
    if dll.is_null() {
        field!("windows_runtime", "unknown");
        return;
    }
    let rtl = unsafe { GetProcAddress(dll, b"RtlGetVersion\0".as_ptr()) };
    if !rtl.is_null() {
        // RtlGetVersion uses NTAPI and accepts a zeroed RTL_OSVERSIONINFOW.
        let get: unsafe extern "system" fn(*mut VersionInfo) -> i32 =
            unsafe { std::mem::transmute(rtl) };
        let mut info: VersionInfo = unsafe { zeroed() };
        info.size = size_of::<VersionInfo>() as u32;
        if unsafe { get(&mut info) } == 0 {
            field!("os_version", format_args!("{}.{}.{}", info.major, info.minor, info.build));
            field!("os_build", info.build);
        }
    }

    let wine = unsafe { GetProcAddress(dll, b"wine_get_version\0".as_ptr()) };
    if wine.is_null() {
        field!("windows_runtime", "native");
        return;
    }
    // Wine returns a static, NUL-terminated version string using the C ABI.
    let get: unsafe extern "C" fn() -> *const c_char = unsafe { std::mem::transmute(wine) };
    let ptr = unsafe { get() };
    field!("windows_runtime", "wine");
    let mut proton = false;
    if !ptr.is_null() {
        let version = unsafe { CStr::from_ptr(ptr) }.to_string_lossy();
        proton = version.to_ascii_lowercase().contains("proton");
        if !version.is_empty() && version.len() <= 128 && !version.chars().any(char::is_control) {
            field!("wine_version", version);
        }
    }
    // Proton can report a plain Wine version. Steam's environment is only
    // a hint, and the paths themselves may contain personal information.
    if proton {
        field!("proton_hint", "wine_version");
    } else if std::env::var_os("PROTON_VERSION").is_some() {
        field!("proton_hint", "version_variable");
    } else if std::env::var_os("STEAM_COMPAT_DATA_PATH").is_some() {
        field!("proton_hint", "steam_compat_environment");
    }
}

fn registry_text(subkey: &str, value: &str) -> Option<String> {
    // Win32 predefined HKEY values are sign-extended on 64-bit targets.
    const HKLM: isize = 0x80000002_u32 as i32 as isize;
    const RRF_RT_REG_SZ: u32 = 2;
    let key: Vec<u16> = subkey.encode_utf16().chain([0]).collect();
    let value: Vec<u16> = value.encode_utf16().chain([0]).collect();
    let mut name = [0u16; 256];
    let mut bytes = size_of_val(&name) as u32;
    // RegGetValueW takes a byte count and includes the terminating NUL.
    let result = unsafe {
        RegGetValueW(HKLM as *mut c_void, key.as_ptr(), value.as_ptr(), RRF_RT_REG_SZ,
            null_mut(), name.as_mut_ptr().cast(), &mut bytes)
    };
    if result != 0 {
        return None;
    }
    let text = text(&name);
    (!text.is_empty()).then_some(text)
}

fn primary_driver(device: &DisplayDevice) -> Option<String> {
    // Limit this optional query to the active adapter's local video key.
    // Log only a numeric version, never a path or a device identifier.
    let key = text(&device.key).to_ascii_lowercase();
    let key = key.strip_prefix(r"\registry\machine\")?;
    if !key.starts_with(r"system\currentcontrolset\control\video\") {
        return None;
    }
    let version = registry_text(key, "DriverVersion")?;
    if version.len() > 64 || !version.contains('.')
        || !version.split('.').all(|n| !n.is_empty() && n.bytes().all(|b| b.is_ascii_digit()))
    {
        return None;
    }
    Some(version)
}

fn displays() {
    const ATTACHED_TO_DESKTOP: u32 = 1;
    const PRIMARY_DEVICE: u32 = 4;
    const MIRRORING_DRIVER: u32 = 8;
    const CURRENT_SETTINGS: u32 = u32::MAX;
    let mut models = Vec::new();
    let mut primary = None;
    for index in 0..64 {
        // All the display structures contain only integers and fixed arrays.
        let mut device: DisplayDevice = unsafe { zeroed() };
        device.size = size_of::<DisplayDevice>() as u32;
        if unsafe { EnumDisplayDevicesW(null(), index, &mut device, 0) } == 0 {
            break;
        }
        if device.flags & (ATTACHED_TO_DESKTOP | MIRRORING_DRIVER) != ATTACHED_TO_DESKTOP {
            continue;
        }
        let model = text(&device.description);
        if !model.is_empty() && !models.contains(&model) {
            models.push(model);
        }
        if device.flags & PRIMARY_DEVICE != 0 && device.name.contains(&0) {
            primary = Some(device.name);
            if let Some(version) = primary_driver(&device) {
                field!("gpu_driver_primary", version);
            }
        }
    }
    if !models.is_empty() {
        field!("gpu_models", models.join(" | "));
    }
    // Physical pixels even in a DPI-virtualized process. Null selects the
    // default display if the adapter list did not mark a primary device.
    let name = primary.as_ref().map_or(null(), |buf| buf.as_ptr());
    let mut mode: DisplayMode = unsafe { zeroed() };
    mode.size = size_of::<DisplayMode>() as u16;
    if unsafe { EnumDisplaySettingsW(name, CURRENT_SETTINGS, &mut mode) } != 0 {
        if mode.width > 0 && mode.height > 0 {
            field!("display_primary", format_args!("{}x{}", mode.width, mode.height));
        }
        if mode.frequency > 1 {
            field!("display_refresh_hz", mode.frequency);
        }
    }
}

pub(super) fn write() {
    version();
    if let Some(model) = registry_text(
        r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString",
    ) {
        field!("cpu_model", model);
    }
    let mut memory: MemoryStatus = unsafe { zeroed() };
    memory.size = size_of::<MemoryStatus>() as u32;
    if unsafe { GlobalMemoryStatusEx(&mut memory) } != 0 {
        field!("memory_total_mib", memory.total_phys / (1024 * 1024));
    }
    displays();
    let mut locale = [0u16; 85]; // LOCALE_NAME_MAX_LENGTH
    if unsafe { GetUserDefaultLocaleName(locale.as_mut_ptr(), locale.len() as i32) } > 1 {
        field!("locale", text(&locale));
    }
}
