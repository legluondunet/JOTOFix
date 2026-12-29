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

#[cfg(not(all(feature = "integrated", any(target_os = "linux", target_os = "windows"))))]
fn engine_path(root: &Path) -> PathBuf {
    root.join(if cfg!(windows) { "JOTOFixEngine.exe" } else { "JOTOFixEngine" })
}

fn option(name: &str, path: &Path) -> OsString {
    let mut value = OsString::from(name);
    value.push(path);
    value
}

// SDL desktop fullscreen preserves the display mode.
// Keep the game's 640x480 logical screen and preserve its aspect ratio.
fn fullscreen_setting(input: &str) -> io::Result<bool> {
    let mut section = false;
    let mut fullscreen = true;
    for line in input.lines() {
        let line = line.trim();
        if line.starts_with('[') && line.ends_with(']') {
            section = line[1..line.len()-1].trim().eq_ignore_ascii_case("JOTOFix");
        } else if section {
            if let Some((key, value)) = line.split_once('=') {
                if key.trim().eq_ignore_ascii_case("Fullscreen") {
                    fullscreen = match value.trim() {
                        "0" => false,
                        "1" => true,
                        _ => return Err(io::Error::new(io::ErrorKind::InvalidData,
                            "JOTOFix.ini: Fullscreen must be 0 or 1")),
                    };
                }
            }
        }
    }
    Ok(fullscreen)
}

fn engine_arguments(game: &Path, config: &Path, saves: &Path, resources: Option<&Path>, fullscreen: bool, hd_overlay: bool) -> Vec<OsString> {
    let mut args = vec![
        option("--path=", game),
        option("--config=", config),
        option("--savepath=", saves),
        OsString::from(if fullscreen { "--fullscreen" } else { "--no-fullscreen" }),
        OsString::from("--stretch-mode=fit"),
    ];
    // Opt-in trial only: OpenGL keeps the overlay at the output resolution.
    // Session-only arguments leave the previous renderer/settings untouched.
    if hd_overlay {
        args.push(OsString::from("--gfx-mode=opengl"));
        args.push(OsString::from("--no-filtering"));
    }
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

// JOTOFix has its own private Director configuration. Skip the upstream
// compatibility prompt, without changing detection flags or error handling.
fn direct_start_config(input: &str) -> String {
    const KEY: &str = "enable_unsupported_game_warning";
    const SETTING: &str = "enable_unsupported_game_warning=false";
    let mut output = String::new();
    let mut global_found = false;
    for line in input.split_inclusive('\n') {
        let trimmed = line.trim();
        if trimmed.eq_ignore_ascii_case("[scummvm]") {
            global_found = true;
            output.push_str(line);
            if !line.ends_with('\n') { output.push('\n'); }
            output.push_str(SETTING);
            output.push('\n');
        } else if trimmed.split_once('=').is_some_and(|(key, _)| key.trim().eq_ignore_ascii_case(KEY)) {
            // Remove stale overrides from this dedicated configuration.
            continue;
        } else {
            output.push_str(line);
        }
    }
    if !global_found {
        output = format!("[scummvm]\n{SETTING}\n{output}");
    }
    output
}

fn edition_config_path(root: &Path, edition: install::Edition) -> PathBuf {
    match edition {
        install::Edition::FrV200 => root.join("state").join("director.ini"),
        install::Edition::EnV201 => root.join("state").join("en-v201").join("director.ini"),
    }
}

// Each portable installation has the same save directory, regardless of edition.
// Only migrate the old English-specific directory when the destination does not
// exist. Never merge or overwrite saves if both directories are present.
fn prepare_save_directory(root: &Path, edition: install::Edition) -> io::Result<PathBuf> {
    let saves = root.join("saves");
    if edition == install::Edition::EnV201 {
        let legacy = root.join("saves-en-v201");
        match fs::symlink_metadata(&legacy) {
            Ok(meta) if meta.is_dir() && !meta.file_type().is_symlink() => {
                match fs::symlink_metadata(&saves) {
                    Err(e) if e.kind() == io::ErrorKind::NotFound => {
                        fs::rename(&legacy, &saves)?;
                        println!("Migrated save directory: {} -> {}", legacy.display(), saves.display());
                    }
                    Ok(_) => eprintln!(
                        "JOTOFix: legacy English saves preserved at {}; using {}. No automatic merge.",
                        legacy.display(), saves.display()),
                    Err(e) => return Err(e),
                }
            }
            Ok(_) => eprintln!("JOTOFix: legacy save path is not a regular directory; left unchanged: {}", legacy.display()),
            Err(e) if e.kind() == io::ErrorKind::NotFound => {},
            Err(e) => return Err(e),
        }
    }
    prepare_directory(&saves)?;
    Ok(saves)
}

pub fn launch() -> io::Result<u8> {
    let root = root()?;
    #[cfg(all(feature = "integrated", any(target_os = "linux", target_os = "windows")))]
    let engine = env::current_exe()?;
    #[cfg(not(all(feature = "integrated", any(target_os = "linux", target_os = "windows"))))]
    let engine = engine_path(&root);
    if !engine.is_file() {
        return Err(io::Error::new(io::ErrorKind::NotFound,
            "JOTOFixEngine missing. Extract the full Build JOTOFix development artifact beside JOTOFix."));
    }
    let game = root.join("game");
    let edition = install::verify(&game)?;
    let saves = prepare_save_directory(&root, edition)?;
    let config = edition_config_path(&root, edition);
    prepare_directory(&root.join("state"))?;
    if edition == install::Edition::EnV201 {
        prepare_directory(&root.join("state").join("en-v201"))?;
    }
    println!("save_path={}", saves.display());
    if let Err(error) = crate::oracle_icon::prepare(&game, &root.join("state")) {
        eprintln!("JOTOFix: {error}; continuing without the Oracle icon");
    }
    if edition == install::Edition::FrV200 && !config.exists() {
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
    let current = match fs::read_to_string(&config) {
        Ok(value) => value,
        Err(e) if e.kind() == io::ErrorKind::NotFound => String::new(),
        Err(e) => return Err(e),
    };
    let updated = direct_start_config(&current);
    if updated != current {
        fs::write(&config, updated)?;
    }
    #[cfg(all(feature = "integrated", any(target_os = "linux", target_os = "windows")))]
    let resources_dir = {
        let path = root.join("state").join("runtime-data");
        crate::runtime_data::prepare(&path)?;
        path
    };
    #[cfg(not(all(feature = "integrated", any(target_os = "linux", target_os = "windows"))))]
    let resources_dir = root.join("runtime-data");
    let resources = if resources_dir.is_dir() {
        Some(resources_dir.as_path())
    } else {
        eprintln!("JOTOFix: runtime-data/ missing; engine may use fallback graphics and fonts");
        None
    };
    let fullscreen = fullscreen_setting(&fs::read_to_string(root.join("JOTOFix.ini"))?)?;
    let hd_overlay = matches!(env::var("JOTOFIX_HD_OVERLAY").as_deref(), Ok("1"));
    let mut command = Command::new(&engine);
    command.current_dir(&root);
    // Re-enter the very same executable in runtime mode. The game retains
    // main-thread SDL ownership, process isolation and existing log capture.
    #[cfg(all(feature = "integrated", any(target_os = "linux", target_os = "windows")))]
    command.arg("--internal-engine");
    command.args(engine_arguments(&game, &config, &saves, resources, fullscreen, hd_overlay));
    println!("runtime_layout={}", if cfg!(all(feature = "integrated", any(target_os = "linux", target_os = "windows"))) {
        "single_executable"
    } else { "external_engine" });
    println!("display_mode={} stretch=fit", if fullscreen { "desktop_fullscreen" } else { "windowed" });
    println!("hd_overlay_trial={}", if hd_overlay { "opengl (unfiltered)" } else { "off (existing renderer)" });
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
    fn compatibility_prompt_is_disabled_without_losing_settings() {
        let original = "[scummvm]\nfullscreen=true\nenable_unsupported_game_warning=true\n[jewels1]\nvolume=42\nenable_unsupported_game_warning=true\n";
        let expected = "[scummvm]\nenable_unsupported_game_warning=false\nfullscreen=true\n[jewels1]\nvolume=42\n";
        assert_eq!(direct_start_config(original), expected);
        assert_eq!(direct_start_config(expected), expected);
        assert_eq!(direct_start_config(""), "[scummvm]\nenable_unsupported_game_warning=false\n");
    }

    #[test]
    fn target_always_follows_all_options() {
        for resources in [None, Some(Path::new("runtime data"))] {
            let args = engine_arguments(Path::new("game"), Path::new("state/director.ini"),
                Path::new("saves"), resources, true, false);
            assert_eq!(args.last().unwrap(), &OsString::from("director:jewels1"));
            assert!(args[..args.len()-1].iter().all(|arg| arg.to_string_lossy().starts_with("--")));
            if resources.is_some() {
                assert!(args.contains(&OsString::from("--extrapath=runtime data")));
                assert!(args.contains(&OsString::from("--themepath=runtime data")));
            }
        }
    }

    #[test]
    fn fullscreen_defaults_to_desktop_and_can_be_disabled() {
        assert!(fullscreen_setting("").unwrap());
        assert!(fullscreen_setting("[scummvm]\nFullscreen=0\n").unwrap());
        assert!(!fullscreen_setting("[JOTOFix]\nFullscreen=0\n").unwrap());
        assert!(fullscreen_setting("[JOTOFix]\nFullscreen=1\n").unwrap());
        assert!(fullscreen_setting("[JOTOFix]\nFullscreen=bad\n").is_err());
        for fullscreen in [false, true] {
            let args = engine_arguments(Path::new("game"), Path::new("state/director.ini"),
                Path::new("saves"), None, fullscreen, false);
            assert!(args.contains(&OsString::from(if fullscreen { "--fullscreen" } else { "--no-fullscreen" })));
            assert!(args.contains(&OsString::from("--stretch-mode=fit")));
            assert_eq!(args.last().unwrap(), &OsString::from("director:jewels1"));
        }
    }

    #[test]
    fn hd_overlay_is_a_reversible_session_only_trial() {
        for fullscreen in [false, true] {
            let normal = engine_arguments(Path::new("game"), Path::new("state/director.ini"),
                Path::new("saves"), None, fullscreen, false);
            let trial = engine_arguments(Path::new("game"), Path::new("state/director.ini"),
                Path::new("saves"), None, fullscreen, true);
            assert!(!normal.iter().any(|arg| arg.to_string_lossy().starts_with("--gfx-mode=")));
            assert!(!normal.contains(&OsString::from("--no-filtering")));
            assert!(trial.contains(&OsString::from("--gfx-mode=opengl")));
            assert!(trial.contains(&OsString::from("--no-filtering")));
            assert_eq!(trial.last().unwrap(), &OsString::from("director:jewels1"));
            let remaining: Vec<_> = trial.into_iter().filter(|arg| arg != &OsString::from("--gfx-mode=opengl") && arg != &OsString::from("--no-filtering")).collect();
            assert_eq!(remaining, normal);
        }
    }

    #[test]
    fn path_option_is_single_argument() {
        assert_eq!(option("--path=", Path::new("a b/game")), OsString::from("--path=a b/game"));
    }
}

#[cfg(test)]
mod edition_tests {
    use super::*;
    struct TestRoot(PathBuf);
    impl TestRoot {
        fn new() -> Self {
            use std::sync::atomic::{AtomicUsize, Ordering};
            static NEXT: AtomicUsize = AtomicUsize::new(0);
            let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos();
            let path = env::temp_dir().join(format!("jotofix-saves-{}-{}-{}", std::process::id(), now, NEXT.fetch_add(1, Ordering::Relaxed)));
            fs::create_dir(&path).unwrap();
            Self(path)
        }
    }
    impl Drop for TestRoot {
        fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); }
    }

    #[test]
    fn save_directory_is_uniform_and_configs_remain_edition_specific() {
        for edition in [install::Edition::FrV200, install::Edition::EnV201] {
            let root = TestRoot::new();
            let saves = prepare_save_directory(&root.0, edition).unwrap();
            assert_eq!(saves, root.0.join("saves"));
            assert!(saves.is_dir());
            assert_eq!(prepare_save_directory(&root.0, edition).unwrap(), saves);
        }
        let root = Path::new("root");
        assert_eq!(edition_config_path(root, install::Edition::FrV200), root.join("state").join("director.ini"));
        assert_eq!(edition_config_path(root, install::Edition::EnV201), root.join("state").join("en-v201").join("director.ini"));
    }

    #[test]
    fn legacy_english_save_directory_is_migrated_without_changing_files() {
        let root = TestRoot::new();
        let legacy = root.0.join("saves-en-v201");
        fs::create_dir(&legacy).unwrap();
        fs::write(legacy.join("example.txt"), b"old save").unwrap();
        let saves = prepare_save_directory(&root.0, install::Edition::EnV201).unwrap();
        assert_eq!(saves, root.0.join("saves"));
        assert_eq!(fs::read(saves.join("example.txt")).unwrap(), b"old save");
        assert!(!legacy.exists());
        assert_eq!(prepare_save_directory(&root.0, install::Edition::EnV201).unwrap(), saves);
    }

    #[test]
    fn existing_save_directories_are_never_merged_or_overwritten() {
        let root = TestRoot::new();
        let legacy = root.0.join("saves-en-v201");
        let saves = root.0.join("saves");
        fs::create_dir(&legacy).unwrap();
        fs::create_dir(&saves).unwrap();
        fs::write(legacy.join("example.txt"), b"old save").unwrap();
        fs::write(saves.join("example.txt"), b"current save").unwrap();
        assert_eq!(prepare_save_directory(&root.0, install::Edition::EnV201).unwrap(), saves);
        assert_eq!(fs::read(legacy.join("example.txt")).unwrap(), b"old save");
        assert_eq!(fs::read(saves.join("example.txt")).unwrap(), b"current save");
    }

    #[test]
    fn french_installation_never_moves_legacy_english_saves() {
        let root = TestRoot::new();
        let legacy = root.0.join("saves-en-v201");
        fs::create_dir(&legacy).unwrap();
        fs::write(legacy.join("example.txt"), b"english save").unwrap();
        let saves = prepare_save_directory(&root.0, install::Edition::FrV200).unwrap();
        assert_eq!(saves, root.0.join("saves"));
        assert!(!saves.join("example.txt").exists());
        assert_eq!(fs::read(legacy.join("example.txt")).unwrap(), b"english save");
    }
}
