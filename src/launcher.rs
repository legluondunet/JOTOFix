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

fn engine_arguments(game: &Path, config: &Path, saves: &Path, resources: Option<&Path>) -> Vec<OsString> {
    let mut args = vec![
        option("--path=", game),
        option("--config=", config),
        option("--savepath=", saves),
    ];
    if let Some(path) = resources {
        args.push(option("--extrapath=", path));
        args.push(option("--themepath=", path));
    }
    // The pinned Director command-line parser requires the target to be last.
    args.push(OsString::from("director:jewels1"));
    args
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
    let config = root.join("state").join("director.ini");
    if !config.exists() {
        // Migrate old engine settings, without changing the existing JOTOFix.ini.
        let old = fs::read_to_string(root.join("JOTOFix.ini"))?;
        let mut engine_ini = String::new();
        let mut skip = false;
        for line in old.lines() {
            let trimmed = line.trim();
            if trimmed.starts_with('[') && trimmed.ends_with(']') {
                skip = trimmed[1..trimmed.len()-1].trim().eq_ignore_ascii_case("JOTOFix");
            }
            if !skip { engine_ini.push_str(line); engine_ini.push('\n'); }
        }
        if !engine_ini.trim().is_empty() {
            fs::OpenOptions::new().create_new(true).write(true).open(&config)
                .and_then(|mut file| std::io::Write::write_all(&mut file, engine_ini.as_bytes()))?;
        }
    }
    let resources = root.join("runtime-data");
    let resources = if resources.is_dir() {
        Some(resources.as_path())
    } else {
        eprintln!("JOTOFix: runtime-data/ missing; engine may use fallback graphics and fonts");
        None
    };
    let mut command = Command::new(&engine);
    command.current_dir(&root).args(engine_arguments(&game, &config, &saves, resources));
    println!("Starting native Director runtime");
    let status = crate::logging::run_engine(&mut command)?;
    println!("engine_exit={status}");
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
    fn target_always_follows_all_options() {
        for resources in [None, Some(Path::new("runtime data"))] {
            let args = engine_arguments(Path::new("game"), Path::new("state/director.ini"),
                Path::new("saves"), resources);
            assert_eq!(args.last().unwrap(), &OsString::from("director:jewels1"));
            assert!(args[..args.len()-1].iter().all(|arg| arg.to_string_lossy().starts_with("--")));
            if resources.is_some() {
                assert!(args.contains(&OsString::from("--extrapath=runtime data")));
                assert!(args.contains(&OsString::from("--themepath=runtime data")));
            }
        }
    }

    #[test]
    fn path_option_is_single_argument() {
        assert_eq!(option("--path=", Path::new("a b/game")), OsString::from("--path=a b/game"));
    }
}
