//! Explicit reference-CD extraction. Original executable/DLL files are data only.
use crate::iso;
use std::collections::BTreeMap;
use std::env;
use std::fs::{self, File, OpenOptions};
use std::io::{self, Read, Seek, SeekFrom};
use std::path::{Path, PathBuf};

const REFERENCE: &str = include_str!("../data/fr-v2-inventory.tsv");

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
        return Err(invalid(format!("French v2.00 inventory mismatch ({} entries):\n{}",
            missing.len(), missing.join("\n"))));
    }
    Ok(result)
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
    let mut image = File::open(path)?;
    let entries = iso::inspect(&mut image)?;
    let selected = plan(&entries, REFERENCE)?;
    let total: u64 = selected.iter().map(|(entry, _)| u64::from(entry.size)).sum();
    println!("reference=FR-Windows-2.00-size-inventory");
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
    println!("Original NE files are retained as data, not executed.");
    if let Err(error) = crate::oracle_icon::prepare(&game, &root.join("state")) {
        eprintln!("JOTOFix: {error}; icon extraction is optional");
    }
    Ok(())
}

// Check the selected resources before launching, without touching an existing installation.
pub fn verify(game: &Path) -> io::Result<()> {
    verify_inventory(game, REFERENCE)
}

fn verify_inventory(game: &Path, manifest: &str) -> io::Result<()> {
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
    println!("verified_files={count}\nverification=path_and_size_match");
    Ok(())
}

pub fn verify_installed() -> io::Result<()> {
    let exe = env::current_exe()?;
    let root = exe.parent().ok_or_else(|| invalid("Executable directory unavailable"))?;
    verify(&root.join("game"))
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
