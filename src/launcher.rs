//! Transitional launcher for the dedicated native Director build.
use crate::install;
use std::env;
use std::ffi::OsString;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;

fn root() -> io::Result<PathBuf> {
    env::current_exe()?.parent().map(Path::to_path_buf)
        .ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "Executable directory missing"))
}

fn engine_path(root: &Path) -> PathBuf {
    root.join(if cfg!(windows) { "JOTOFixEngine.exe" } else { "JOTOFixEngine" })
}

fn option(name: &str, path: &Path) -> OsString {
    let mut value = OsString::from(name);
    value.push(path);
    value
}

fn prepare_directory(path: &Path) -> io::Result<()> {
    match fs::symlink_metadata(path) {
        Ok(meta) if meta.is_dir() && !meta.file_type().is_symlink() => Ok(()),
        Ok(_) => Err(io::Error::new(io::ErrorKind::InvalidInput,
            format!("Expected a regular directory: {}", path.display()))),
        Err(e) if e.kind() == io::ErrorKind::NotFound => fs::create_dir(path),
        Err(e) => Err(e),
    }
}

pub fn launch() -> io::Result<u8> {
    let root = root()?;
    let engine = engine_path(&root);
    if !engine.is_file() {
        return Err(io::Error::new(io::ErrorKind::NotFound,
            "JOTOFixEngine missing. Extract the full Build JOTOFix development artifact beside JOTOFix."));
    }
    let game = root.join("game");
    install::verify(&game)?;
    let saves = root.join("saves");
    prepare_directory(&saves)?;
    prepare_directory(&root.join("state"))?;
    let status = Command::new(&engine)
        .current_dir(&root)
        .arg(option("--path=", &game))
        .arg(option("--config=", &root.join("JOTOFix.ini")))
        .arg(option("--savepath=", &saves))
        .arg("director:jewels1")
        .status()?;
    if status.success() {
        Ok(0)
    } else {
        Err(io::Error::new(io::ErrorKind::Other, format!("Director runtime exited with {status}")))
    }
}

pub fn automatic() -> io::Result<u8> {
    let root = root()?;
    let game = root.join("game");
    match fs::symlink_metadata(&game) {
        Ok(_) => {},
        Err(e) if e.kind() == io::ErrorKind::NotFound => {
            install::install(&crate::find_iso()?, false)?;
        }
        Err(e) => return Err(e),
    }
    launch()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn path_option_is_single_argument() {
        assert_eq!(option("--path=", Path::new("a b/game")), OsString::from("--path=a b/game"));
    }
}
