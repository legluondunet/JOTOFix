macro_rules! println {
    ($($arg:tt)*) => { crate::logging::line(false, &format!($($arg)*)) };
}
macro_rules! eprintln {
    ($($arg:tt)*) => { crate::logging::line(true, &format!($($arg)*)) };
}
mod logging;
mod iso;
mod install;
mod launcher;
#[cfg(all(feature = "integrated", any(target_os = "linux", target_os = "windows")))]
mod runtime_data;
mod ne;
mod oracle_icon;

use std::env;
use std::fs::{self, File};
use std::io::{self, Read, Seek, SeekFrom};
use std::path::{Path, PathBuf};
use std::process::ExitCode;

fn find_iso() -> io::Result<PathBuf> {
    let exe = env::current_exe()?;
    let dir = exe.parent().ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "Executable directory missing"))?;
    let mut images = Vec::new();
    for entry in fs::read_dir(dir)? {
        let path = entry?.path();
        if path.is_file() && path.extension().and_then(|ext| ext.to_str()).map_or(false, |ext| ext.eq_ignore_ascii_case("iso")) {
            images.push(path);
        }
    }
    if images.len() != 1 {
        return Err(io::Error::new(io::ErrorKind::InvalidInput, "Place exactly one ISO beside JOTOFix or use --inspect-iso PATH"));
    }
    Ok(images.remove(0))
}

fn inspect_iso(path: &Path) -> io::Result<u8> {
    let files = iso::inspect(&mut File::open(path)?)?;
    println!("ISO: {}\nInventory columns: size, path, byte offset", path.display());
    let (mut dxr, mut cmv, mut mov) = (0, 0, 0);
    let (mut jewels, mut navload, mut movieidx, mut catplayr) = (false, false, false, false);
    for entry in &files {
        println!("{}\t{}\t{}", entry.size, entry.path, entry.offset);
        let relative = entry.path.to_ascii_lowercase();
        let base = relative.rsplit('/').next().unwrap_or(&relative);
        dxr += usize::from(base.ends_with(".dxr"));
        cmv += usize::from(base.ends_with(".cmv"));
        mov += usize::from(base.ends_with(".mov"));
        jewels |= relative == "jewels.exe";
        navload |= base == "navload.dxr";
        movieidx |= base == "movieidx.dll";
        catplayr |= base == "catplayr.dll";
    }
    let found = |present| if present { "found" } else { "missing" };
    println!("\nFiles: {}\nDXR: {dxr}\nCMV: {cmv}\nMOV: {mov}", files.len());
    println!("JEWELS.EXE: {}\nNAVLOAD.DXR: {}\nMOVIEIDX.DLL: {}\nCATPLAYR.DLL: {}",
        found(jewels), found(navload), found(movieidx), found(catplayr));
    // A supported retail inventory, rather than CMV-specific heuristics, also
    // recognizes the earlier Windows QuickTime edition.
    let edition = install::identify(&files);
    let candidate = edition.is_ok();
    println!("Jewels Windows CD candidate: {}", if candidate { "yes" } else { "no" });
    match edition {
        Ok(edition) => println!("Edition: {} (path and size inventory only)", edition.id()),
        Err(_) => println!("Edition: unverified"),
    }
    Ok(if candidate { 0 } else { 2 })
}

fn inspect_imports(path: &Path) -> io::Result<u8> {
    let mut file = File::open(path)?;
    let entries = iso::inspect(&mut file)?;
    let mut parsed = 0;
    let mut errors = 0;
    let mut skipped = 0;
    println!("ISO import inventory: {}", path.display());
    for entry in entries {
        let relative = entry.path.to_ascii_lowercase();
        if !(relative.ends_with(".exe") || relative.ends_with(".dll") ||
             relative.ends_with(".x16") || relative.ends_with(".x32") || relative.ends_with(".qtw")) {
            continue;
        }
        if relative.starts_with("qtime/") || relative.starts_with("drivers/") {
            skipped += 1;
            continue;
        }
        println!("\n[{}] ({} bytes)", entry.path, entry.size);
        if entry.size > 16 * 1024 * 1024 {
            println!("Skipped: exceeds diagnostic size limit");
            skipped += 1;
            continue;
        }
        file.seek(SeekFrom::Start(entry.offset))?;
        let mut data = vec![0; entry.size as usize];
        file.read_exact(&mut data)?;
        match ne::inspect(&data) {
            Ok(Some(imports)) => {
                parsed += 1;
                println!("NE modules: {}", imports.modules.join(", "));
                for (module, symbol) in imports.symbols {
                    match symbol {
                        ne::Symbol::Ordinal(n) => println!("  {module}!#{n}"),
                        ne::Symbol::Name(name) => println!("  {module}!{name}"),
                    }
                }
            }
            Ok(None) => { skipped += 1; println!("Not an NE executable"); }
            Err(error) => { errors += 1; println!("NE parse error: {error}"); }
        }
    }
    println!("\nNE parsed: {parsed}\nSkipped: {skipped}\nParse errors: {errors}");
    println!("Static imports only; dynamically loaded modules and calls are not covered.");
    Ok(if parsed == 0 || errors != 0 { 2 } else { 0 })
}

fn run(mut args: Vec<std::ffi::OsString>) -> io::Result<u8> {
    let force_log = args.first().map_or(false, |arg| arg == "--log");
    if force_log { args.remove(0); }
    if force_log || !matches!(args.as_slice(), [arg] if arg == "--help" || arg == "--version") {
        logging::init(force_log)?;
    }
    match args.as_slice() {
        [] => launcher::automatic(),
        [arg] if arg == "--version" => {
            println!("JOTOFix {} (installer prototype; revision {})", env!("CARGO_PKG_VERSION"), option_env!("JOTOFIX_BUILD_REVISION").unwrap_or("local"));
            Ok(0)
        }
        [arg] if arg == "--verify" => { install::verify_installed()?; Ok(0) }
        [arg] if arg == "--launch-only" => launcher::launch(),
        [arg] if arg == "--extract-icon" => {
            let exe = env::current_exe()?;
            let root = exe.parent().ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "Executable directory missing"))?;
            oracle_icon::prepare(&root.join("game"), &root.join("state"))?;
            Ok(0)
        }
        [arg] if arg == "--personalize-icon" => {
            #[cfg(windows)]
            {
                let exe = env::current_exe()?;
                let root = exe.parent().ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "Executable directory missing"))?;
                oracle_icon::personalize(root)?;
                Ok(0)
            }
            #[cfg(not(windows))]
            {
                Err(io::Error::new(io::ErrorKind::Unsupported,
                    "Executable icon personalization is Windows-only; use --extract-icon for a desktop PNG."))
            }
        }
        [arg] if arg == "--help" => {
            println!("Usage: JOTOFix [--log] [--inspect-iso PATH | --inspect-imports PATH | --plan-install PATH | --install-only PATH | --verify | --launch-only | --extract-icon | --personalize-icon | --version | --help]");
            Ok(0)
        }
        [arg, path] if arg == "--inspect-iso" => inspect_iso(Path::new(path)),
        [arg, path] if arg == "--inspect-imports" => inspect_imports(Path::new(path)),
        [arg, path] if arg == "--plan-install" => { install::install(Path::new(path), true)?; Ok(0) }
        [arg, path] if arg == "--install-only" => { install::install(Path::new(path), false)?; Ok(0) }
        _ => Err(io::Error::new(io::ErrorKind::InvalidInput, "Invalid arguments. See --help.")),
    }
}

fn main() -> ExitCode {
    match run(env::args_os().skip(1).collect()) {
        Ok(code) => ExitCode::from(code),
        Err(error) => {
            eprintln!("JOTOFix: {error}");
            ExitCode::FAILURE
        }
    }
}

// Called once by the native C++ executable's main, before SDL is initialized.
// POSIX arguments remain valid during this call; Windows reads its Unicode command line.
#[cfg(all(feature = "integrated", any(target_os = "linux", target_os = "windows")))]
#[no_mangle]
pub unsafe extern "C" fn jotofix_rust_main(
    argc: std::os::raw::c_int,
    argv: *const *const std::os::raw::c_char,
) -> std::os::raw::c_int {
    #[cfg(unix)]
    use std::ffi::{CStr, OsString};
    #[cfg(unix)]
    use std::os::unix::ffi::OsStringExt;
    if argc < 1 || argv.is_null() {
        return 2;
    }
    let result = std::panic::catch_unwind(|| {
        #[cfg(unix)]
        let args = (1..argc as usize)
            .map(|i| OsString::from_vec(unsafe { CStr::from_ptr(*argv.add(i)) }.to_bytes().to_vec()))
            .collect();
        #[cfg(windows)]
        let args = std::env::args_os().skip(1).collect();
        match run(args) {
            Ok(code) => i32::from(code),
            Err(error) => {
                eprintln!("JOTOFix: {error}");
                1
            }
        }
    });
    result.unwrap_or(1)
}
