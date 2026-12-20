//! Free engine assets embedded at build time from the pinned Director checkout.
//! Cache only the four named resources inside state/, never original CD data.
use std::borrow::Cow;
use std::fs::{self, OpenOptions};
use std::os::raw::{c_int, c_ulong};
use std::io::{self, Write};
use std::path::Path;
use std::time::{SystemTime, UNIX_EPOCH};

const ASSETS: &[(&str, &[u8])] = &[
    ("classicmacfonts.dat", include_bytes!(concat!(env!("JOTOFIX_ENGINE_SOURCE"), "/dists/engine-data/classicmacfonts.dat"))),
    ("macgui.dat", include_bytes!(concat!(env!("JOTOFIX_ENGINE_SOURCE"), "/dists/engine-data/macgui.dat"))),
    ("fonts.dat", include_bytes!(concat!(env!("JOTOFIX_ENGINE_SOURCE"), "/dists/engine-data/fonts.dat"))),
    ("translations.dat", include_bytes!(env!("JOTOFIX_PACKED_TRANSLATIONS"))),
];

// The Director runtime already links zlib. c_ulong matches its ABI on
// LP64 Linux and LLP64 Windows; no new runtime library is required.
#[link(name = "z")]
extern "C" {
    fn uncompress(dest: *mut u8, dest_len: *mut c_ulong,
                  source: *const u8, source_len: c_ulong) -> c_int;
}

fn decode_translations(packed: &[u8]) -> io::Result<Vec<u8>> {
    let invalid = || io::Error::new(io::ErrorKind::InvalidData,
        "Invalid packed translations resource");
    if packed.len() <= 4 {
        return Err(invalid());
    }
    let size = u32::from_le_bytes(packed[..4].try_into().unwrap()) as usize;
    if size == 0 || size > 64 * 1024 * 1024 {
        return Err(invalid());
    }
    let source = &packed[4..];
    let source_len = c_ulong::try_from(source.len()).map_err(|_| invalid())?;
    let mut decoded = vec![0u8; size];
    let mut decoded_len = size as c_ulong;
    // Both buffers are valid for their declared lengths and do not overlap.
    // zlib verifies the stream checksum and respects the output buffer bound.
    let status = unsafe {
        uncompress(decoded.as_mut_ptr(), &mut decoded_len,
                   source.as_ptr(), source_len)
    };
    if status != 0 || decoded_len != size as c_ulong {
        return Err(invalid());
    }
    Ok(decoded)
}

fn asset_bytes<'a>(name: &str, bytes: &'a [u8]) -> io::Result<Cow<'a, [u8]>> {
    if name == "translations.dat" {
        Ok(Cow::Owned(decode_translations(bytes)?))
    } else {
        Ok(Cow::Borrowed(bytes))
    }
}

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
        let decoded = asset_bytes(name, bytes)?;
        restored += usize::from(restore_asset(&dir.join(name), decoded.as_ref())?);
    }
    println!("runtime_assets=embedded files={} restored={restored}", ASSETS.len());
    Ok(restored)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn packed_translations_match_pinned_source() {
        let packed = include_bytes!(env!("JOTOFIX_PACKED_TRANSLATIONS"));
        let original = include_bytes!(concat!(env!("JOTOFIX_ENGINE_SOURCE"), "/gui/themes/translations.dat"));
        assert!(packed.len() < original.len());
        assert_eq!(decode_translations(packed).unwrap().as_slice(), original);
        assert!(decode_translations(&packed[..4]).is_err());
        assert!(decode_translations(&packed[..packed.len() - 1]).is_err());
        let mut corrupt = packed.to_vec();
        let last = corrupt.len() - 1;
        corrupt[last] ^= 1;
        assert!(decode_translations(&corrupt).is_err());
        let mut bad_length = packed.to_vec();
        bad_length[..4].copy_from_slice(&0u32.to_le_bytes());
        assert!(decode_translations(&bad_length).is_err());
    }

    #[test]
    fn embedded_assets_are_restored_and_repaired() {
        let nonce = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
        let dir = std::env::temp_dir().join(format!("jotofix-assets-{}-{nonce}", std::process::id()));
        assert_eq!(ASSETS.len(), 4);
        assert_eq!(prepare(&dir).unwrap(), ASSETS.len());
        assert!(!dir.join("gui-icons.dat").exists());
        assert!(!dir.join("scummremastered.zip").exists());
        for &(name, bytes) in ASSETS {
            assert!(!bytes.is_empty());
            let expected = asset_bytes(name, bytes).unwrap();
            assert_eq!(fs::read(dir.join(name)).unwrap().as_slice(), expected.as_ref());
        }
        assert_eq!(prepare(&dir).unwrap(), 0);
        fs::write(dir.join("fonts.dat"), b"broken cache").unwrap();
        fs::write(dir.join("translations.dat"), b"broken translations").unwrap();
        assert_eq!(prepare(&dir).unwrap(), 2);
        assert_eq!(prepare(&dir).unwrap(), 0);
        // Do not touch unrelated files, including optional resources cached by an older build.
        fs::write(dir.join("gui-icons.dat"), b"prior cache").unwrap();
        fs::write(dir.join("scummremastered.zip"), b"prior cache").unwrap();
        assert_eq!(prepare(&dir).unwrap(), 0);
        assert_eq!(fs::read(dir.join("gui-icons.dat")).unwrap().as_slice(), b"prior cache");
        assert_eq!(fs::read(dir.join("scummremastered.zip")).unwrap().as_slice(), b"prior cache");
        fs::remove_dir_all(&dir).unwrap();
    }
}
