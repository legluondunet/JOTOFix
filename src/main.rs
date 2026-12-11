mod iso;

use std::env;
use std::fs::{self, File};
use std::io;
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
    println!("ISO: {}", path.display());
    let (mut dxr, mut cmv, mut mov) = (0, 0, 0);
    let (mut jewels, mut navload, mut movieidx, mut catplayr) = (false, false, false, false);
    for entry in &files {
        println!("{}\t{}", entry.size, entry.path);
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
    let candidate = jewels && navload && movieidx && catplayr && cmv > 0;
    println!("Jewels Windows CD candidate: {}\nEdition: unverified", if candidate { "yes" } else { "no" });
    Ok(if candidate { 0 } else { 2 })
}

fn run() -> io::Result<u8> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    match args.as_slice() {
        [] => inspect_iso(&find_iso()?),
        [arg] if arg == "--version" => {
            println!("JOTOFix {} (ISO inspection prototype)", env!("CARGO_PKG_VERSION"));
            Ok(0)
        }
        [arg] if arg == "--help" => {
            println!("Usage: JOTOFix [--inspect-iso PATH | --version | --help]");
            Ok(0)
        }
        [arg, path] if arg == "--inspect-iso" => inspect_iso(Path::new(path)),
        _ => Err(io::Error::new(io::ErrorKind::InvalidInput, "Invalid arguments. See --help.")),
    }
}

fn main() -> ExitCode {
    match run() {
        Ok(code) => ExitCode::from(code),
        Err(error) => {
            eprintln!("JOTOFix: {error}");
            ExitCode::FAILURE
        }
    }
}
