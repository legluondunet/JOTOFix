//! Open an ISO or expose the data track of a CUE/BIN pair as a logical ISO.
use crate::{cue, sector::SectorReader};
use std::fs::{self, File};
use std::io::{self, Read, Seek};
use std::path::{Path, PathBuf};

const MAX_CUE_BYTES: u64 = 256 * 1024;

fn extension(path: &Path, wanted: &str) -> bool {
    path.extension().and_then(|ext| ext.to_str()).is_some_and(|ext| ext.eq_ignore_ascii_case(wanted))
}

pub(crate) fn discover(dir: &Path) -> io::Result<PathBuf> {
    let mut image = None;
    for entry in fs::read_dir(dir)? {
        let path = entry?.path();
        // A BIN is the backing file of its CUE, never a second candidate.
        if (extension(&path, "iso") || extension(&path, "cue")) && path.is_file() {
            if image.is_some() {
                return Err(io::Error::new(io::ErrorKind::InvalidInput,
                    "Multiple ISO/CUE images found. Select one with --install-only PATH (.iso or .cue), then launch JOTOFix."));
            }
            image = Some(path);
        }
    }
    image.ok_or_else(|| io::Error::new(io::ErrorKind::NotFound,
        "Place one ISO or a CUE with its BIN beside JOTOFix, or use --install-only PATH (.iso or .cue)."))
}

// Prefer the spelling on the disc. Handle Windows-style filename casing on
// case-sensitive hosts without picking arbitrarily between two different files.
fn sibling(dir: &Path, name: &str) -> io::Result<PathBuf> {
    let exact = dir.join(name);
    let path = if exact.try_exists()? {
        exact
    } else {
        let mut found = None;
        for entry in fs::read_dir(dir)? {
            let entry = entry?;
            if entry.file_name().to_str().is_some_and(|n| n.eq_ignore_ascii_case(name))
                && found.replace(entry.path()).is_some() {
                return Err(io::Error::new(io::ErrorKind::InvalidData,
                    format!("Ambiguous CD image filename: {name}")));
            }
        }
        found.ok_or_else(|| io::Error::new(io::ErrorKind::NotFound,
            format!("Missing CD image file: {}", exact.display())))?
    };
    if !fs::symlink_metadata(&path)?.is_file() {
        return Err(io::Error::new(io::ErrorKind::InvalidInput,
            format!("Expected a regular CD image file: {}", path.display())));
    }
    Ok(path)
}

pub(crate) trait Image: Read + Seek {}
impl<T: Read + Seek> Image for T {}

pub(crate) fn open(path: &Path) -> io::Result<Box<dyn Image>> {
    let is_bin = extension(path, "bin");
    if !is_bin && !extension(path, "cue") {
        return Ok(Box::new(File::open(path)?));
    }

    let dir = path.parent().filter(|p| !p.as_os_str().is_empty()).unwrap_or(Path::new("."));
    let sheet = if is_bin {
        let companion = path.with_extension("cue");
        let name = companion.file_name().and_then(|s| s.to_str())
            .ok_or_else(|| io::Error::new(io::ErrorKind::InvalidInput, "Specify the .cue path instead"))?;
        sibling(dir, name)?
    } else {
        path.to_owned()
    };
    let mut bytes = Vec::new();
    File::open(&sheet)?.take(MAX_CUE_BYTES + 1).read_to_end(&mut bytes)?;
    if bytes.len() as u64 > MAX_CUE_BYTES {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "CUE sheet exceeds 256 KiB"));
    }
    // Older Western European CUE writers also used a single byte for accented letters.
    let text = String::from_utf8(bytes)
        .unwrap_or_else(|e| e.as_bytes().iter().map(|&b| char::from(b)).collect());
    let track = cue::parse(&text).map_err(|e|
        io::Error::new(e.kind(), format!("{}: {e}", sheet.display())))?;
    let bin = sibling(dir, &track.file_name)?;
    if is_bin && fs::canonicalize(path)? != fs::canonicalize(&bin)? {
        return Err(io::Error::new(io::ErrorKind::InvalidInput,
            "The companion CUE points to a different BIN. Specify the .cue path instead."));
    }
    let file = File::open(&bin)?;
    let len = file.metadata()?.len();
    let stride = track.mode.stride();
    let end = track.end_sector.unwrap_or(len / stride);
    // A following audio track uses 2352-byte sectors even when data is cooked.
    let valid_end = match track.end_sector {
        Some(_) if end < len / stride => (len - end * stride) % 2352 == 0,
        Some(_) => false,
        None => len % stride == 0,
    };
    if !valid_end || end <= track.first_sector {
        return Err(io::Error::new(io::ErrorKind::InvalidData,
            format!("Invalid CUE track bounds or incomplete {stride}-byte sector in {}", bin.display())));
    }
    let count = end - track.first_sector;
    let reader = SectorReader::new(file, track.mode, track.first_sector, count)?;
    println!("image=cue-bin mode={:?} first_sector={} sectors={count} logical_bytes={}",
        track.mode, track.first_sector, count * 2048);
    Ok(Box::new(reader))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::SeekFrom;
    use std::sync::atomic::{AtomicUsize, Ordering};

    const CUE: &str = "CATALOG 0000000000000\r\nFILE \"JEWELSCD.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n";
    static ID: AtomicUsize = AtomicUsize::new(0);

    struct Temp(PathBuf);
    impl Temp {
        fn new() -> Self {
            let path = std::env::temp_dir().join(format!("JOTOFix CD {}-{}",
                std::process::id(), ID.fetch_add(1, Ordering::Relaxed)));
            fs::create_dir(&path).unwrap();
            Self(path)
        }
    }
    impl Drop for Temp {
        fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); }
    }

    fn raw(byte: u8) -> Vec<u8> {
        let mut sector = vec![0; 2352];
        sector[1..11].fill(0xff);
        sector[15] = 1;
        sector[16..2064].fill(byte);
        sector
    }

    #[test]
    fn auto_discovers_pair_and_reads_data_across_headers() {
        let dir = Temp::new();
        let cue = dir.0.join("JEWELSCD.CUE");
        let bin = dir.0.join("JEWELSCD.bin");
        fs::write(&bin, [raw(1), raw(2)].concat()).unwrap();
        assert!(discover(&dir.0).is_err());
        fs::write(&cue, CUE).unwrap();
        assert_eq!(discover(&dir.0).unwrap(), cue);
        for path in [&cue, &bin] {
            let mut reader = open(path).unwrap();
            assert_eq!(reader.seek(SeekFrom::End(0)).unwrap(), 4096);
            reader.seek(SeekFrom::Start(2046)).unwrap();
            let mut bytes = [0; 5];
            reader.read_exact(&mut bytes).unwrap();
            assert_eq!(bytes, [1, 1, 2, 2, 2]);
        }
        let iso = dir.0.join("JEWELSCD.iso");
        fs::write(&iso, b"existing").unwrap();
        assert!(discover(&dir.0).is_err());
        fs::remove_file(cue).unwrap();
        assert_eq!(discover(&dir.0).unwrap(), iso);
        assert!(open(&bin).is_err());
    }

    #[test]
    fn ignores_stored_pregap_and_following_audio() {
        let dir = Temp::new();
        let cue = dir.0.join("test.cue");
        let text = CUE.replace("00:00:00", "00:00:01")
            + "TRACK 02 AUDIO\nINDEX 00 00:00:02\nINDEX 01 00:00:03\n";
        fs::write(&cue, text).unwrap();
        fs::write(dir.0.join("jewelscd.BIN"), [raw(1), raw(2), vec![0; 4704]].concat()).unwrap();
        let mut data = Vec::new();
        open(&cue).unwrap().read_to_end(&mut data).unwrap();
        assert_eq!(data, vec![2; 2048]);
    }

    #[test]
    fn unusable_pairs_fail_before_installation() {
        let dir = Temp::new();
        let cue = dir.0.join("JEWELSCD.cue");
        let bin = dir.0.join("JEWELSCD.bin");
        fs::write(&cue, CUE).unwrap();
        assert!(open(&cue).is_err());
        fs::write(&bin, [0; 2351]).unwrap();
        assert!(open(&cue).is_err());
        fs::write(&bin, raw(1)).unwrap();
        fs::write(&cue, CUE.replace("00:00:00", "00:00:01")).unwrap();
        assert!(open(&cue).is_err());
        fs::write(dir.0.join("other.bin"), raw(2)).unwrap();
        fs::write(&cue, CUE.replace("JEWELSCD.bin", "other.bin")).unwrap();
        assert!(open(&bin).is_err());
    }
}
