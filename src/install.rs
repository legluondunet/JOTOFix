//! Explicit edition-specific CD extraction. Original executable/DLL files are data only.
use crate::iso;
use std::collections::BTreeMap;
use std::env;
use std::fs::{self, OpenOptions};
use std::io::{self, Read, Seek, SeekFrom};
use std::path::{Path, PathBuf};

const DE_REFERENCE: &str = include_str!("../data/de-windows-inventory.tsv");
const FR_REFERENCE: &str = include_str!("../data/fr-v2-inventory.tsv");
const EN_REFERENCE: &str = include_str!("../data/en-v201-inventory.tsv");
const EN_V200_REFERENCE: &str = include_str!("../data/en-v200-inventory.tsv");
const EN_V300_REFERENCE: &str = include_str!("../data/en-v300-inventory.tsv");

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Edition { FrV200, EnV201, EnV200, DeWindows, EnV300 }

const EDITIONS: [Edition; 5] = [
    Edition::FrV200, Edition::EnV201, Edition::EnV200, Edition::DeWindows, Edition::EnV300,
];

impl Edition {
    pub fn id(self) -> &'static str {
        match self {
            Self::FrV200 => "fr-v200",
            Self::EnV201 => "en-v201",
            Self::EnV200 => "en-v200",
            Self::DeWindows => "de-windows",
            Self::EnV300 => "en-v300",
        }
    }

    fn reference(self) -> &'static str {
        match self {
            Self::FrV200 => "FR-Windows-2.00-size-inventory",
            Self::EnV201 => "EN-Windows-2.0.1-size-inventory",
            Self::EnV200 => "EN-Windows-2.00-QuickTime-size-inventory",
            Self::DeWindows => "DE-Windows-2.00-CMV-size-inventory",
            Self::EnV300 => "EN-Windows-3.0-Director7-size-inventory",
        }
    }

    fn manifest(self) -> &'static str {
        match self {
            Self::FrV200 => FR_REFERENCE,
            Self::EnV201 => EN_REFERENCE,
            Self::EnV200 => EN_V200_REFERENCE,
            Self::DeWindows => DE_REFERENCE,
            Self::EnV300 => EN_V300_REFERENCE,
        }
    }

    pub(crate) fn prepare_icon(self, game: &Path, state: &Path) -> io::Result<()> {
        // The D4 icon extractor expects cipher/shared.dxr and a specific cast.
        if self == Self::EnV300 {
            crate::logging::detail("oracle_icon=default (Director 7 shared.cxt)");
            return Ok(());
        }
        crate::oracle_icon::prepare(game, state)
    }
}

fn invalid(message: impl Into<String>) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message.into())
}

fn plan<'a>(entries: &'a [iso::Entry], manifest: &str) -> io::Result<Vec<(&'a iso::Entry, String)>> {
    let mut index: BTreeMap<String, Vec<&iso::Entry>> = BTreeMap::new();
    for entry in entries {
        index.entry(entry.path.to_ascii_lowercase()).or_default().push(entry);
    }
    let mut result = Vec::new();
    let mut missing = Vec::new();
    for line in manifest.lines() {
        let (path, size) = line.split_once('\t').ok_or_else(|| invalid("Invalid built-in inventory"))?;
        let size = size.parse::<u32>().map_err(|_| invalid("Invalid built-in size"))?;
        match index.get(path) {
            Some(candidates) => {
                let mut matching: Vec<_> = candidates.iter().copied()
                    .filter(|entry| entry.size == size).collect();
                matching.sort_by_key(|entry| entry.offset);
                matching.dedup_by_key(|entry| entry.offset);
                let details = candidates.iter().map(|entry|
                    format!("{} bytes at offset {}", entry.size, entry.offset))
                    .collect::<Vec<_>>().join(", ");
                match matching.as_slice() {
                    [entry] => result.push((*entry, path.to_owned())),
                    [] => missing.push(format!("{path}: expected {size} bytes, found {details}")),
                    _ if size == 0 => result.push((matching[0], path.to_owned())),
                    _ => missing.push(format!("{path}: ambiguous matching extents for {size} bytes ({details})")),
                }
            }
            None => missing.push(format!("{path}: missing")),
        }
    }
    if !missing.is_empty() {
        return Err(invalid(format!("Inventory mismatch ({} entries):\n{}",
            missing.len(), missing.join("\n"))));
    }
    Ok(result)
}

// Require exactly one complete, unambiguous inventory. Do not select by
// executable name, partial matches, locale, ISO filename or first match.
fn select_plan(entries: &[iso::Entry]) -> io::Result<(Edition, Vec<(&iso::Entry, String)>)> {
    let mut matched = Vec::new();
    let mut failures = Vec::new();
    for edition in EDITIONS {
        match plan(entries, edition.manifest()) {
            Ok(selected) => matched.push((edition, selected)),
            Err(error) => failures.push(format!("{}: {error}", edition.id())),
        }
    }
    match matched.len() {
        1 => Ok(matched.pop().unwrap()),
        0 => Err(invalid(format!("No supported retail CD inventory matched:\n{}", failures.join("\n")))),
        _ => Err(invalid("Ambiguous CD: more than one supported retail inventory matched")),
    }
}

pub fn identify(entries: &[iso::Entry]) -> io::Result<Edition> {
    select_plan(entries).map(|(edition, _)| edition)
}

fn copy_exact<R: Read + Seek>(reader: &mut R, entry: &iso::Entry, dest: &Path) -> io::Result<()> {
    reader.seek(SeekFrom::Start(entry.offset))?;
    let mut file = OpenOptions::new().write(true).create_new(true).open(dest)?;
    let copied = io::copy(&mut reader.take(u64::from(entry.size)), &mut file)?;
    if copied != u64::from(entry.size) {
        return Err(io::Error::new(io::ErrorKind::UnexpectedEof, "Truncated ISO file"));
    }
    file.sync_all()?;
    Ok(())
}

pub fn install(path: &Path, dry_run: bool) -> io::Result<()> {
    if !dry_run {
        if let Some(name) = path.file_name() {
            crate::logging::detail(&format!("image_name={}", name.to_string_lossy().replace(['\r', '\n'], " ")));
        }
    }
    let mut image = crate::disc::open(path)?;
    let entries = iso::inspect(&mut image)?;
    let (edition, selected) = select_plan(&entries)?;
    let total: u64 = selected.iter().map(|(entry, _)| u64::from(entry.size)).sum();
    println!("edition={}\nreference={}", edition.id(), edition.reference());
    println!("identity=path_and_size_match_only");
    println!("selected_files={}\nexcluded_files={}\nselected_bytes={total}",
        selected.len(), entries.len() - selected.len());
    println!("apple_quicktime_selected=0");
    if dry_run {
        for (entry, path) in selected {
            println!("{}\t{path}", entry.size);
        }
        println!("result=plan_ok");
        return Ok(());
    }

    let executable = env::current_exe()?;
    let root = executable.parent().ok_or_else(|| invalid("Executable directory unavailable"))?;
    let game = root.join("game");
    let staging = root.join("game.installing");
    ensure_absent(&game)?;
    // Refuse existing staging paths rather than touching an unrelated directory.
    fs::create_dir(&staging)?;
    let result = extract(&mut image, &selected, &staging, total)
        .and_then(|_| {
            ensure_absent(&game)?;
            fs::rename(&staging, &game)
        });
    if let Err(error) = result {
        // Only clean the fresh staging directory created by this invocation.
        if let Err(cleanup) = fs::remove_dir_all(&staging) {
            eprintln!("Staging cleanup failed: {cleanup}");
        }
        return Err(error);
    }
    println!("\nresult=install_ok\ninstall_path={}", game.display());
    report_cd_version(&game, edition);
    println!("Original binaries are retained as data, not executed.");
    if let Err(error) = edition.prepare_icon(&game, &root.join("state")) {
        eprintln!("JOTOFix: {error}; icon extraction is optional");
    }
    Ok(())
}

fn report_cd_version(game: &Path, edition: Edition) {
    // Release text is diagnostic only. Never use it to identify an edition.
    let len = match edition {
        Edition::DeWindows => 35,
        Edition::EnV300 => 26,
        _ => return,
    };
    let mut bytes = [0u8; 35];
    if fs::File::open(game.join("version.txt"))
        .and_then(|mut file| file.read_exact(&mut bytes[..len])).is_ok() {
        let text: String = bytes[..len].iter().map(|&b|
            if b.is_ascii_graphic() { char::from(b) } else { ' ' }).collect();
        println!("cd_version_text={}", text.trim());
    }
}

// Check the selected resources before launching, without touching an existing installation.
pub fn verify(game: &Path) -> io::Result<Edition> {
    let mut matched = Vec::new();
    let mut failures = Vec::new();
    for edition in EDITIONS {
        match verify_inventory(game, edition.manifest()) {
            Ok(count) => matched.push((edition, count)),
            Err(error) => failures.push(format!("{}: {error}", edition.id())),
        }
    }
    match matched.as_slice() {
        [(edition, count)] => {
            println!("edition={}\nverified_files={count}\nverification=path_and_size_match", edition.id());
            report_cd_version(game, *edition);
            Ok(*edition)
        }
        [] => Err(invalid(format!("No supported installation inventory matched:\n{}", failures.join("\n")))),
        _ => Err(invalid("Ambiguous installed edition")),
    }
}

fn verify_inventory(game: &Path, manifest: &str) -> io::Result<usize> {
    let meta = fs::symlink_metadata(game)?;
    if !meta.is_dir() || meta.file_type().is_symlink() {
        return Err(invalid("game/ must be a regular directory"));
    }
    let mut issues = Vec::new();
    let mut count = 0;
    for line in manifest.lines() {
        let (relative, size) = line.split_once('\t').ok_or_else(|| invalid("Invalid built-in inventory"))?;
        let expected = size.parse::<u64>().map_err(|_| invalid("Invalid built-in size"))?;
        let path = game.join(relative);
        // Reject symlinked intermediate directories and files.
        let mut current = game.to_path_buf();
        let mut safe = true;
        for component in Path::new(relative).components() {
            current.push(component);
            match fs::symlink_metadata(&current) {
                Ok(m) if !m.file_type().is_symlink() => {},
                _ => { safe = false; break; }
            }
        }
        match fs::symlink_metadata(&path) {
            Ok(m) if safe && m.is_file() && m.len() == expected => count += 1,
            Ok(m) => issues.push(format!("{relative}: expected regular file of {expected} bytes, found {} bytes or invalid path", m.len())),
            Err(e) => issues.push(format!("{relative}: {e}")),
        }
    }
    if !issues.is_empty() {
        return Err(invalid(format!("Installation verification failed ({} entries):\n{}",
            issues.len(), issues.join("\n"))));
    }
    Ok(count)
}

pub fn verify_installed() -> io::Result<()> {
    let exe = env::current_exe()?;
    let root = exe.parent().ok_or_else(|| invalid("Executable directory unavailable"))?;
    verify(&root.join("game")).map(|_| ())
}

fn ensure_absent(path: &Path) -> io::Result<()> {
    match fs::symlink_metadata(path) {
        Ok(_) => Err(io::Error::new(io::ErrorKind::AlreadyExists,
            format!("Refusing to overwrite {}", path.display()))),
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(()),
        Err(error) => Err(error),
    }
}

fn extract<R: Read + Seek>(image: &mut R, selected: &[(&iso::Entry, String)],
    staging: &Path, total: u64) -> io::Result<()> {
    let mut done = 0u64;
    for (index, (entry, relative)) in selected.iter().enumerate() {
        // Paths are supplied by the built-in reference inventory, not arbitrary ISO names.
        let dest: PathBuf = staging.join(relative);
        fs::create_dir_all(dest.parent().ok_or_else(|| invalid("Missing destination parent"))?)?;
        copy_exact(image, entry, &dest)?;
        done += u64::from(entry.size);
        let percent = if total == 0 { 100 } else { done * 100 / total };
        println!("[{percent:3}%] {}/{} {relative}", index + 1, selected.len());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs::File;
    use std::io::Cursor;

    fn item(path: &str, size: u32) -> iso::Entry {
        iso::Entry { path: path.into(), size, offset: 2 }
    }

    #[test]
    fn only_manifest_entries_selected_case_insensitively() {
        let entries = [item("JEWELS.EXE", 3), item("QTIME/BIN/QTIM.DLL", 5),
            item("VIDEO/MOVIE1.CMV", 7)];
        let selected = plan(&entries, "jewels.exe\t3\nvideo/movie1.cmv\t7\n").unwrap();
        assert_eq!(selected.len(), 2);
        assert_eq!(selected[0].1, "jewels.exe");
    }

    #[test]
    fn excluded_duplicate_is_ignored_and_required_size_selects_unique_record() {
        let entries = [
            item("CIPDEMO/JEWELS.MAP", 482), item("CIPDEMO/JEWELS.MAP", 646),
            item("CIPHER/JEWELS.MAP", 100), item("CIPHER/JEWELS.MAP", 200),
        ];
        let selected = plan(&entries, "cipher/jewels.map\t200\n").unwrap();
        assert_eq!(selected.len(), 1);
        assert_eq!(selected[0].0.size, 200);
    }

    #[test]
    fn hybrid_windows_quicktime_data_forks_are_selected_not_mac_resources() {
        let mut entries = profile_entries(Edition::EnV200);
        // Original CD metadata: the data and resource forks share a path.
        entries.extend([
            iso::Entry { path: "CIPHER/DUMMY.MOV".into(), size: 3199, offset: 4096 },
            iso::Entry { path: "MUSIC/CREDITS.AIF".into(), size: 286, offset: 8192 },
            iso::Entry { path: "CIPHER/STAGE/CCURSOR.XOB".into(), size: 2654, offset: 12288 },
        ]);
        let (edition, selected) = select_plan(&entries).unwrap();
        assert_eq!(edition, Edition::EnV200);
        assert_eq!(selected.len(), 775);
        assert_eq!(selected.iter().filter(|(_, path)| path.ends_with(".mov")).count(), 700);
        assert_eq!(selected.iter().filter(|(_, path)| path.ends_with(".aif")).count(), 29);
        assert!(selected.iter().any(|(entry, path)| path == "cipher/dummy.mov" && entry.size == 129506));
        assert!(selected.iter().any(|(entry, path)| path == "music/credits.aif" && entry.size == 1396396));
        assert!(selected.iter().any(|(entry, path)| path == "cipher/stage/ccursor.xob" && entry.size == 0));
        assert!(!selected.iter().any(|(_, path)| path.starts_with("qtime/")));
        // The small resource fork alone cannot match the retail profile.
        entries.retain(|entry| !(entry.path.eq_ignore_ascii_case("cipher/dummy.mov") && entry.size == 129506));
        assert!(identify(&entries).is_err());
    }

    #[test]
    fn german_cmv_disc_selects_retail_data_forks_and_requires_its_own_files() {
        let mut entries = profile_entries(Edition::DeWindows);
        entries.extend([
            item("CIPDEMO/NAVLOAD.DXR", 403980), item("CIPHER/NAVLOAD.DXR", 531),
            item("CIPHER/NAVIGO.MOV", 7688), item("VERSION.TXT", 332),
            item("CIPHER/STAGE/MOVIEIDX.XOBJ", 17787), item("VIDEO/HQVIDEO/MOVDEMO.IDX", 332),
        ]);
        let (edition, selected) = select_plan(&entries).unwrap();
        assert_eq!(edition, Edition::DeWindows);
        assert_eq!(selected.len(), 189);
        assert_eq!(selected.iter().map(|(entry, _)| u64::from(entry.size)).sum::<u64>(), 632429682);
        assert_eq!(selected.iter().filter(|(_, path)| path.ends_with(".cmv")).count(), 29);
        for (name, size) in [
            ("cipher/navload.dxr", 405236), ("cipher/navigo.mov", 2847866),
            ("cipher/stage/movieidx.xobj", 0), ("video/hqvideo/movdemo.idx", 274),
            ("version.txt", 35), ("eloigrmn.dll", 311296),
        ] {
            assert!(selected.iter().any(|(entry, path)| path == name && entry.size == size));
        }
        assert!(!selected.iter().any(|(_, path)| path.starts_with("cipdemo/")));
        entries.retain(|entry| entry.path != "eloigrmn.dll");
        entries.push(item("ELOIENGL.DLL", 311296));
        assert!(identify(&entries).is_err());
    }

    #[test]
    fn director7_disc_selects_exact_retail_files_and_rejects_missing_cast() {
        let mut entries = profile_entries(Edition::EnV300);
        entries.extend([
            item("JOTO/INTRO.MOV", 10318), item("VERSION.TXT", 332),
            item("PuzzleMap.BMP", 2670), item("XTRAS/FileXtra", 17683),
            item("LaunchJewels.exe", 2028892), item("QT3/qt31win95.exe", 7198006),
        ]);
        let (edition, selected) = select_plan(&entries).unwrap();
        assert_eq!(edition, Edition::EnV300);
        assert_eq!(selected.len(), 373);
        for (extension, count) in [(".dxr", 28), (".aif", 28), (".mov", 308)] {
            assert_eq!(selected.iter().filter(|(_, path)| path.ends_with(extension)).count(), count);
        }
        for (file, size) in [
            ("jewels.exe", 2023828), ("joto/intro.dxr", 21136), ("joto/shared.cxt", 2003461),
            ("joto/intro.mov", 21708725), ("xtras/budapi.x32", 137728), ("xtras/filextra", 21083),
            ("puzzlemap.bmp", 607238), ("version.txt", 26),
        ] {
            assert!(selected.iter().any(|(entry, path)| path == file && entry.size == size));
        }
        assert!(!selected.iter().any(|(_, path)| path.starts_with("qt3/") || path == "launchjewels.exe"));
        entries.retain(|entry| entry.path != "joto/shared.cxt");
        assert!(identify(&entries).is_err());
    }

    #[test]
    fn ambiguous_required_file_is_rejected() {
        let entries = [item("JEWELS.EXE", 3), iso::Entry {
            path: "JEWELS.EXE".into(), size: 3, offset: 100,
        }];
        let error = plan(&entries, "jewels.exe\t3\n").unwrap_err();
        assert!(error.to_string().contains("ambiguous matching extents"));
    }

    #[test]
    fn mismatch_rejected_before_extraction() {
        let entries = [item("JEWELS.EXE", 4)];
        assert!(plan(&entries, "jewels.exe\t3\n").is_err());
        assert!(plan(&entries, "cipher/navload.dxr\t5\n").is_err());
    }

    #[test]
    fn installed_inventory_detects_wrong_size_and_missing_files() {
        let dir = env::temp_dir().join(format!("jotofix-verify-{}-{}",
            std::process::id(), std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        fs::create_dir(&dir).unwrap();
        fs::write(dir.join("sample.bin"), b"abc").unwrap();
        assert!(verify_inventory(&dir, "sample.bin\t3\n").is_ok());
        assert!(verify_inventory(&dir, "sample.bin\t4\n").is_err());
        assert!(verify_inventory(&dir, "missing.bin\t3\n").is_err());
        fs::remove_dir_all(dir).unwrap();
    }

    fn detector_movie(edition: Edition) -> &'static str {
        if edition == Edition::EnV300 { "joto/intro.dxr" } else { "cipher/navload.dxr" }
    }

    fn profile_entries(edition: Edition) -> Vec<iso::Entry> {
        edition.manifest().lines().map(|line| {
            let (path, size) = line.split_once('\t').unwrap();
            item(path, size.parse().unwrap())
        }).collect()
    }

    #[test]
    fn distinct_retail_profiles_and_partial_cd_rejection() {
        for edition in EDITIONS {
            let mut entries = profile_entries(edition);
            let (_, files) = select_plan(&entries).unwrap();
            assert_eq!(files.len(), edition.manifest().lines().count());
            assert_eq!(identify(&entries).unwrap(), edition);
            // A demo or damaged disc cannot qualify on two detector files alone.
            entries.retain(|entry| entry.path == "jewels.exe" || entry.path == detector_movie(edition));
            assert!(identify(&entries).is_err());
        }
        let mut both = profile_entries(Edition::FrV200);
        both.extend(profile_entries(Edition::EnV201));
        assert!(identify(&both).unwrap_err().to_string().contains("Ambiguous CD"));
    }

    #[test]
    fn profile_rejects_ambiguous_and_incomplete_resources() {
        for edition in EDITIONS {
            let mut items = profile_entries(edition);
            let movie = items.iter().find(|e| e.path == detector_movie(edition)).unwrap();
            let duplicate = iso::Entry { path: movie.path.clone(), size: movie.size, offset: movie.offset + 2048 };
            items.push(duplicate);
            assert!(identify(&items).is_err());
            let mut items = profile_entries(edition);
            items.iter_mut().find(|e| e.path == detector_movie(edition)).unwrap().size += 1;
            assert!(identify(&items).is_err());
        }
    }

    #[cfg(unix)] // Sparse fixture files; avoid allocating a full CD on Windows.
    #[test]
    fn installed_profiles_preserve_exact_inventory_and_reject_mixed_data() {
        let dir = env::temp_dir().join(format!("jotofix-edition-{}-{}",
            std::process::id(), std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        fs::create_dir(&dir).unwrap();
        for edition in EDITIONS {
            let game = dir.join(edition.id());
            fs::create_dir(&game).unwrap();
            for entry in profile_entries(edition) {
                let file = game.join(&entry.path);
                fs::create_dir_all(file.parent().unwrap()).unwrap();
                // Sparse synthetic stand-ins: verification checks paths and sizes only.
                File::create(file).unwrap().set_len(u64::from(entry.size)).unwrap();
            }
            assert_eq!(verify(&game).unwrap(), edition);
            File::create(game.join(detector_movie(edition))).unwrap().set_len(1).unwrap();
            assert!(verify(&game).is_err());
        }
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn extraction_exact_and_no_overwrite() {
        let dir = env::temp_dir().join(format!("jotofix-test-{}-{}",
            std::process::id(), std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        fs::create_dir(&dir).unwrap();
        let dest = dir.join("sample.bin");
        let mut reader = Cursor::new(b"xxabcTAIL");
        let entry = item("sample.bin", 3);
        copy_exact(&mut reader, &entry, &dest).unwrap();
        assert_eq!(fs::read(&dest).unwrap(), b"abc");
        assert!(copy_exact(&mut reader, &entry, &dest).is_err());
        fs::remove_dir_all(dir).unwrap();
    }
}
