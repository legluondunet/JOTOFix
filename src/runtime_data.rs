//! Free engine assets embedded at build time from the pinned Director checkout.
//! Cache only the six named resources inside state/, never original CD data.
use std::fs::{self, OpenOptions};
use std::io::{self, Write};
use std::path::Path;
use std::time::{SystemTime, UNIX_EPOCH};

const ASSETS: &[(&str, &[u8])] = &[
    ("classicmacfonts.dat", include_bytes!(concat!(env!("JOTOFIX_ENGINE_SOURCE"), "/dists/engine-data/classicmacfonts.dat"))),
    ("macgui.dat", include_bytes!(concat!(env!("JOTOFIX_ENGINE_SOURCE"), "/dists/engine-data/macgui.dat"))),
    ("fonts.dat", include_bytes!(concat!(env!("JOTOFIX_ENGINE_SOURCE"), "/dists/engine-data/fonts.dat"))),
    ("translations.dat", include_bytes!(concat!(env!("JOTOFIX_ENGINE_SOURCE"), "/gui/themes/translations.dat"))),
    ("gui-icons.dat", include_bytes!(concat!(env!("JOTOFIX_ENGINE_SOURCE"), "/gui/themes/gui-icons.dat"))),
    ("scummremastered.zip", include_bytes!(concat!(env!("JOTOFIX_ENGINE_SOURCE"), "/gui/themes/scummremastered.zip"))),
];

fn restore_asset(path: &Path, bytes: &[u8]) -> io::Result<bool> {
    match fs::symlink_metadata(path) {
        Ok(meta) if meta.is_file() && !meta.file_type().is_symlink() => {
            if fs::read(path)? == bytes {
                return Ok(false);
            }
        }
        Ok(_) => return Err(io::Error::new(io::ErrorKind::InvalidInput,
            format!("Expected a regular runtime asset: {}", path.display()))),
        Err(e) if e.kind() == io::ErrorKind::NotFound => {}
        Err(e) => return Err(e),
    }
    // Write in the same directory, then rename atomically. An interrupted write
    // cannot leave a partial asset at its final path. Never follow a symlink.
    let nonce = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos();
    let mut temporary = path.as_os_str().to_os_string();
    temporary.push(format!(".tmp-{}-{nonce}", std::process::id()));
    let temporary = std::path::PathBuf::from(temporary);
    let mut file = OpenOptions::new().write(true).create_new(true).open(&temporary)?;
    let result = file.write_all(bytes).and_then(|_| file.sync_all());
    drop(file);
    let result = result.and_then(|_| fs::rename(&temporary, path));
    if result.is_err() {
        let _ = fs::remove_file(&temporary);
    }
    result.map(|_| true)
}

pub fn prepare(dir: &Path) -> io::Result<usize> {
    match fs::symlink_metadata(dir) {
        Ok(meta) if meta.is_dir() && !meta.file_type().is_symlink() => {}
        Ok(_) => return Err(io::Error::new(io::ErrorKind::InvalidInput,
            format!("Expected a regular runtime cache directory: {}", dir.display()))),
        Err(e) if e.kind() == io::ErrorKind::NotFound => {
            match fs::create_dir(dir) {
                Ok(()) => {}
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {
                    let meta = fs::symlink_metadata(dir)?;
                    if !meta.is_dir() || meta.file_type().is_symlink() {
                        return Err(io::Error::new(io::ErrorKind::InvalidInput, "Invalid runtime cache directory"));
                    }
                }
                Err(e) => return Err(e),
            }
        }
        Err(e) => return Err(e),
    }
    let mut restored = 0;
    for &(name, bytes) in ASSETS {
        restored += usize::from(restore_asset(&dir.join(name), bytes)?);
    }
    println!("runtime_assets=embedded files={} restored={restored}", ASSETS.len());
    Ok(restored)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn embedded_assets_are_restored_and_repaired() {
        let nonce = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
        let dir = std::env::temp_dir().join(format!("jotofix-assets-{}-{nonce}", std::process::id()));
        assert_eq!(prepare(&dir).unwrap(), ASSETS.len());
        for &(name, bytes) in ASSETS {
            assert!(!bytes.is_empty());
            assert_eq!(fs::read(dir.join(name)).unwrap(), bytes);
        }
        assert_eq!(prepare(&dir).unwrap(), 0);
        fs::write(dir.join("fonts.dat"), b"broken cache").unwrap();
        assert_eq!(prepare(&dir).unwrap(), 1);
        assert_eq!(prepare(&dir).unwrap(), 0);
        fs::remove_dir_all(&dir).unwrap();
    }
}
