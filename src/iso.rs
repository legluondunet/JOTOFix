//! Read-only ISO9660 primary / Joliet directory inventory.
use std::collections::{HashMap, HashSet};
use std::io::{self, Read, Seek, SeekFrom};

const BLOCK: u64 = 2048;
const MAX_DIRECTORY: u64 = 32 * 1024 * 1024;
const MAX_ENTRIES: usize = 100_000;

#[derive(Debug)]
pub struct Entry {
    pub path: String,
    pub size: u32,
    pub offset: u64,
}

#[derive(Clone, Copy, PartialEq, Eq)]
struct Record {
    extent: u32,
    size: u32,
    directory: bool,
}

fn invalid(message: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message)
}

fn both_u32(bytes: &[u8]) -> io::Result<u32> {
    let le = u32::from_le_bytes(bytes[..4].try_into().unwrap());
    let be = u32::from_be_bytes(bytes[4..8].try_into().unwrap());
    if le != be {
        return Err(invalid("ISO9660 inconsistent byte order"));
    }
    Ok(le)
}

fn record(bytes: &[u8]) -> io::Result<(Record, &[u8])> {
    if bytes.len() < 34 || bytes[0] as usize != bytes.len() {
        return Err(invalid("Invalid ISO9660 directory record"));
    }
    let n = bytes[32] as usize;
    if n == 0 || 33 + n > bytes.len() {
        return Err(invalid("Invalid ISO9660 identifier"));
    }
    if bytes[26] != 0 || bytes[27] != 0 || bytes[25] & 0x80 != 0 {
        return Err(invalid("Interleaved or multi-extent records are unsupported"));
    }
    let extent = both_u32(&bytes[2..10])?
        .checked_add(bytes[1] as u32)
        .ok_or_else(|| invalid("Extent overflow"))?;
    Ok((
        Record {
            extent,
            size: both_u32(&bytes[10..18])?,
            directory: bytes[25] & 2 != 0,
        },
        &bytes[33..33 + n],
    ))
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Encoding { Primary, Joliet }

// Primary identifiers are historically byte strings. Do not guess a legacy
// encoding (e.g. MacRoman or a DOS code page), and do not use lossy UTF-8.
// Preserve valid UTF-8, and encode each non-ASCII byte of invalid UTF-8 as
// %HH. Reserve '%' in every primary name so literal percent sequences never
// collide with the escaped byte values. These are inventory keys, not filenames
// written to disk (installation writes only reference manifest paths).
fn primary_name(raw: &[u8]) -> String {
    if let Ok(name) = std::str::from_utf8(raw) {
        return name.replace('%', "%25");
    }
    const HEX: &[u8; 16] = b"0123456789ABCDEF";
    let mut name = String::with_capacity(raw.len());
    for &byte in raw {
        if byte >= 128 || byte == b'%' {
            name.push('%');
            name.push(char::from(HEX[usize::from(byte >> 4)]));
            name.push(char::from(HEX[usize::from(byte & 15)]));
        } else {
            // Leave ASCII separators/controls visible to the shared path check.
            name.push(char::from(byte));
        }
    }
    name
}

fn file_name(raw: &[u8], encoding: Encoding) -> io::Result<String> {
    let decoded = match encoding {
        Encoding::Primary => primary_name(raw),
        Encoding::Joliet => {
            if raw.len() % 2 != 0 {
                return Err(invalid("Odd-length Joliet identifier"));
            }
            let units: Vec<_> = raw.chunks_exact(2)
                .map(|pair| u16::from_be_bytes([pair[0], pair[1]])).collect();
            String::from_utf16(&units).map_err(|_| invalid("Invalid Joliet identifier"))?
        }
    };
    let name = decoded.as_str();
    let name = match name.rsplit_once(';') {
        Some((base, version)) if !version.is_empty() && version.bytes().all(|b| b.is_ascii_digit()) => base,
        _ => name,
    };
    let name = name.trim_end_matches('.');
    if name.is_empty() || name == "." || name == ".." ||
        name.bytes().any(|b| b < 32 || matches!(b, b'/' | b'\\' | b':')) {
        return Err(invalid("Invalid ISO9660 path component"));
    }
    Ok(name.to_owned())
}

struct Scanner<'a, R> {
    reader: &'a mut R,
    volume_size: u64,
    image_size: u64,
    directories: HashSet<(u32, u32)>,
    encoding: Encoding,
    paths: HashMap<String, Vec<Record>>,
    entry_count: usize,
    files: Vec<Entry>,
}

impl<R: Read + Seek> Scanner<'_, R> {
    fn check_extent(&self, rec: Record, path: &str) -> io::Result<u64> {
        let start = u64::from(rec.extent) * BLOCK;
        let end = start + u64::from(rec.size);
        // Hybrid / legacy discs can have regular file data beyond the
        // declared ISO volume, but no read may exceed the physical image.
        // Keep directory metadata within its declared volume.
        let error = if end > self.image_size {
            Some("ISO9660 extent outside image")
        } else if rec.directory && end > self.volume_size {
            Some("ISO9660 directory extent outside volume")
        } else {
            None
        };
        if let Some(message) = error {
            return Err(invalid(&format!(
                "{message}: path={:?}, tree={:?}, LBA={}, size={} bytes, end={} bytes, declared volume={} bytes, image={} bytes",
                if path.is_empty() { "/" } else { path }, self.encoding, rec.extent,
                rec.size, end, self.volume_size, self.image_size)));
        }
        Ok(start)
    }

    fn walk(&mut self, rec: Record, parent: &str, depth: usize) -> io::Result<()> {
        if depth > 64 || u64::from(rec.size) > MAX_DIRECTORY || !rec.directory {
            return Err(invalid("Unsupported ISO9660 directory"));
        }
        if !self.directories.insert((rec.extent, rec.size)) {
            return Err(invalid("Repeated or cyclic ISO9660 directory"));
        }
        let start = self.check_extent(rec, parent)?;
        self.reader.seek(SeekFrom::Start(start))?;
        let mut bytes = vec![0; rec.size as usize];
        self.reader.read_exact(&mut bytes)?;
        let mut pos = 0;
        while pos < bytes.len() {
            let len = bytes[pos] as usize;
            if len == 0 {
                pos = (pos / BLOCK as usize + 1) * BLOCK as usize;
                continue;
            }
            if len > bytes.len() - pos || pos % BLOCK as usize + len > BLOCK as usize {
                return Err(invalid("Directory record crosses sector boundary"));
            }
            let (child, raw) = record(&bytes[pos..pos + len])?;
            pos += len;
            if raw == [0] || raw == [1] {
                continue;
            }
            let name = file_name(raw, self.encoding)?;
            let path = if parent.is_empty() { name } else { format!("{parent}/{name}") };
            let key = path.to_ascii_lowercase();
            let offset = self.check_extent(child, &path)?;
            if self.encoding == Encoding::Primary && std::str::from_utf8(raw).is_err() {
                eprintln!("JOTOFix: ISO9660 warning: non-UTF8 primary identifier represented with %HH byte escapes: path={path:?}, LBA={}", child.extent);
            }
            self.entry_count += 1;
            if self.entry_count > MAX_ENTRIES {
                return Err(invalid("ISO directory entry limit exceeded"));
            }
            let candidates = self.paths.entry(key).or_default();
            if candidates.contains(&child) {
                continue;
            }
            if !candidates.is_empty() {
                if child.directory || candidates.iter().any(|r| r.directory) {
                    return Err(invalid(&format!("Conflicting ISO directory path: {path}")));
                }
                // File aliases may have different sizes/extents on old CDs.
                // Keep all candidates; installation resolves against its reference inventory.
            }
            candidates.push(child);
            if child.directory {
                self.walk(child, &path, depth + 1)?;
            } else {
                let end = offset + u64::from(child.size);
                if end > self.volume_size {
                    eprintln!("JOTOFix: ISO9660 warning: file outside declared volume but inside image: path={path:?}, tree={:?}, LBA={}, size={} bytes, end={end} bytes, declared volume={} bytes, image={} bytes",
                        self.encoding, child.extent, child.size, self.volume_size, self.image_size);
                }
                self.files.push(Entry { path, size: child.size, offset });
            }
        }
        Ok(())
    }
}

pub fn inspect<R: Read + Seek>(reader: &mut R) -> io::Result<Vec<Entry>> {
    let image_size = reader.seek(SeekFrom::End(0))?;
    let mut sector = [0u8; BLOCK as usize];
    let mut primary = None;
    let mut joliet = None;
    let mut terminated = false;
    for index in 16..=255u64 {
        reader.seek(SeekFrom::Start(index * BLOCK))?;
        reader.read_exact(&mut sector)?;
        if &sector[1..6] != b"CD001" || sector[6] != 1 {
            return Err(invalid("Not a supported ISO9660 volume descriptor"));
        }
        if sector[0] == 255 {
            terminated = true;
            break;
        }
        let joliet_level = if sector[0] == 2 && &sector[88..90] == b"%/" {
            match sector[90] { b'@' => 1, b'C' => 2, b'E' => 3, _ => 0 }
        } else { 0 };
        if (sector[0] == 1 && primary.is_none()) || joliet_level > 0 {
            if sector[128..132] != [0, 8, 8, 0] {
                return Err(invalid("Only 2048-byte ISO logical blocks are supported"));
            }
            let volume_size = u64::from(both_u32(&sector[80..88])?) * BLOCK;
            if volume_size > image_size || volume_size < 17 * BLOCK {
                return Err(invalid(&format!("ISO9660 invalid declared volume: descriptor LBA={index}, declared volume={volume_size} bytes, image={image_size} bytes")));
            }
            let len = sector[156] as usize;
            let (root, _) = record(&sector[156..156 + len])?;
            if joliet_level == 0 {
                primary = Some((volume_size, root));
            } else if joliet.as_ref().map_or(true, |(level, _, _)| joliet_level > *level) {
                joliet = Some((joliet_level, volume_size, root));
            }
        }
    }
    if !terminated {
        return Err(invalid("Missing ISO9660 descriptor terminator"));
    }
    let (primary_size, primary_root) = primary.ok_or_else(|| invalid("Missing ISO9660 primary volume"))?;
    let (volume_size, root, encoding) = match joliet {
        Some((_, size, root)) => (size, root, Encoding::Joliet),
        None => (primary_size, primary_root, Encoding::Primary),
    };
    let mut scanner = Scanner {
        reader, volume_size, image_size, encoding, directories: HashSet::new(),
        paths: HashMap::new(), entry_count: 0, files: Vec::new(),
    };
    scanner.walk(root, "", 0)?;
    scanner.files.sort_by(|a, b| a.path.cmp(&b.path).then(a.size.cmp(&b.size)).then(a.offset.cmp(&b.offset)));
    Ok(scanner.files)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    fn put_both(dst: &mut [u8], n: u32) {
        dst[..4].copy_from_slice(&n.to_le_bytes());
        dst[4..8].copy_from_slice(&n.to_be_bytes());
    }

    fn make_record(name: &[u8], extent: u32, size: u32, directory: bool) -> Vec<u8> {
        let len = 33 + name.len() + usize::from(name.len() % 2 == 0);
        let mut r = vec![0; len];
        r[0] = len as u8;
        put_both(&mut r[2..10], extent);
        put_both(&mut r[10..18], size);
        r[25] = if directory { 2 } else { 0 };
        r[28..32].copy_from_slice(&[1, 0, 0, 1]);
        r[32] = name.len() as u8;
        r[33..33+name.len()].copy_from_slice(name);
        r
    }

    fn image() -> Vec<u8> {
        let mut iso = vec![0; 24 * 2048];
        let pvd = &mut iso[16*2048..17*2048];
        pvd[0] = 1;
        pvd[1..7].copy_from_slice(b"CD001\x01");
        put_both(&mut pvd[80..88], 24);
        pvd[128..132].copy_from_slice(&[0, 8, 8, 0]);
        let root = make_record(&[0], 20, 2048, true);
        pvd[156..156+root.len()].copy_from_slice(&root);
        iso[17*2048..17*2048+7].copy_from_slice(b"\xffCD001\x01");
        let records = [
            root,
            make_record(&[1], 20, 2048, true),
            make_record(b"JEWELS.EXE;1", 21, 100, false),
            make_record(b"VIDEO", 22, 2048, true),
        ].concat();
        iso[20*2048..20*2048+records.len()].copy_from_slice(&records);
        let file = make_record(b"MOVIE1.CMV;1", 23, 100, false);
        iso[22*2048..22*2048+file.len()].copy_from_slice(&file);
        iso
    }

    #[test]
    fn nested_files() {
        let files = inspect(&mut Cursor::new(image())).unwrap();
        assert_eq!(files.len(), 2);
        assert_eq!(files[0].path, "JEWELS.EXE");
        assert_eq!(files[1].path, "VIDEO/MOVIE1.CMV");
        assert_eq!(files[1].size, 100);
    }

    #[test]
    fn prefers_joliet_long_names() {
        let mut iso = image();
        let mut svd = iso[16*2048..17*2048].to_vec();
        svd[0] = 2;
        svd[88..91].copy_from_slice(b"%/E");
        let root = make_record(&[0], 22, 2048, true);
        svd[156..156+root.len()].copy_from_slice(&root);
        iso[17*2048..18*2048].copy_from_slice(&svd);
        iso[18*2048..18*2048+7].copy_from_slice(b"\xffCD001\x01");
        let name: Vec<u8> = "mapnavigator.xobj;1".encode_utf16()
            .flat_map(u16::to_be_bytes).collect();
        let records = [root, make_record(&name, 23, 100, false)].concat();
        iso[22*2048..23*2048].fill(0);
        iso[22*2048..22*2048+records.len()].copy_from_slice(&records);
        let files = inspect(&mut Cursor::new(iso)).unwrap();
        assert_eq!(files.len(), 1);
        assert_eq!(files[0].path, "mapnavigator.xobj");
    }

    #[test]
    fn identical_alias_is_deduplicated_but_distinct_extents_are_retained() {
        let mut iso = image();
        let records = [
            make_record(&[0], 20, 2048, true),
            make_record(b"JEWELS.EXE;1", 21, 100, false),
            make_record(b"JEWELS.EXE;2", 21, 100, false),
        ].concat();
        iso[20*2048..21*2048].fill(0);
        iso[20*2048..20*2048+records.len()].copy_from_slice(&records);
        assert_eq!(inspect(&mut Cursor::new(&iso)).unwrap().len(), 1);
        let last = make_record(b"JEWELS.EXE;2", 23, 100, false);
        let at = 20*2048+records.len()-last.len();
        iso[at..at+last.len()].copy_from_slice(&last);
        let files = inspect(&mut Cursor::new(iso)).unwrap();
        assert_eq!(files.len(), 2);
        assert!(files.iter().all(|f| f.path == "JEWELS.EXE"));
        assert_ne!(files[0].offset, files[1].offset);
    }

    #[test]
    fn truncated_volume() {
        let mut iso = image();
        iso.truncate(23*2048);
        assert!(inspect(&mut Cursor::new(iso)).is_err());
    }

    #[test]
    fn file_extent_beyond_declared_volume_is_readable_within_image() {
        let mut iso = image();
        let rec = make_record(b"MOVIE1.CMV;1", 25, 100, false);
        iso[22*2048..22*2048+rec.len()].copy_from_slice(&rec);
        iso.resize(28*2048, 0);
        // Synthetic payload verifies that the inventory retains its real offset,
        // rather than clipping or relocating the extent to the declared volume.
        iso[25*2048..25*2048+100].fill(42);
        let mut reader = Cursor::new(iso);
        let files = inspect(&mut reader).unwrap();
        let entry = files.iter().find(|f| f.path == "VIDEO/MOVIE1.CMV").unwrap();
        assert_eq!(entry.offset, 25*2048);
        assert_eq!(entry.size, 100);
        reader.seek(SeekFrom::Start(entry.offset)).unwrap();
        let mut payload = [0; 100];
        reader.read_exact(&mut payload).unwrap();
        assert_eq!(payload, [42; 100]);
    }

    #[test]
    fn physically_truncated_extent_is_rejected_with_both_limits() {
        let mut iso = image();
        let rec = make_record(b"MOVIE1.CMV;1", 25, 100, false);
        iso[22*2048..22*2048+rec.len()].copy_from_slice(&rec);
        // The entire declared volume is present, but part of the referenced file is missing.
        iso.resize(25*2048+99, 0);
        let msg = inspect(&mut Cursor::new(&iso)).unwrap_err().to_string();
        assert!(msg.contains("extent outside image"));
        assert!(msg.contains("VIDEO/MOVIE1.CMV"));
        assert!(msg.contains("LBA=25"));
        assert!(msg.contains("declared volume=49152 bytes"));
        assert!(msg.contains("image=51299 bytes"));
        iso.resize(25*2048+100, 0);
        assert!(inspect(&mut Cursor::new(iso)).is_ok());
    }

    #[test]
    fn out_of_volume_directory_is_still_rejected() {
        let mut iso = image();
        let rec = make_record(b"EXTRA", 25, 2048, true);
        let old_len = usize::from(iso[22*2048]);
        iso[22*2048..22*2048+old_len].fill(0);
        iso[22*2048..22*2048+rec.len()].copy_from_slice(&rec);
        iso.resize(28*2048, 0);
        let msg = inspect(&mut Cursor::new(iso)).unwrap_err().to_string();
        assert!(msg.contains("directory extent outside volume"));
        assert!(msg.contains("VIDEO/EXTRA"));
    }

    #[test]
    fn file_crossing_declared_boundary_is_retained() {
        let mut iso = image();
        let rec = make_record(b"MOVIE1.CMV;1", 23, 2049, false);
        iso[22*2048..22*2048+rec.len()].copy_from_slice(&rec);
        iso.resize(25*2048, 0);
        let files = inspect(&mut Cursor::new(iso)).unwrap();
        let entry = files.iter().find(|f| f.path == "VIDEO/MOVIE1.CMV").unwrap();
        assert_eq!(entry.offset, 23*2048);
        assert_eq!(entry.size, 2049);
    }

    #[test]
    fn primary_legacy_names_are_lossless_and_distinct() {
        let cases: &[(&[u8], &str)] = &[
            (b"CAF\xe9.TXT;1", "CAF%E9.TXT"),
            (b"CAF\x8e.TXT;1", "CAF%8E.TXT"),
            (b"CAF%E9.TXT;1", "CAF%25E9.TXT"),
            ("CAFé.TXT;1".as_bytes(), "CAFé.TXT"),
            (b"JEWELS.EXE;1", "JEWELS.EXE"),
        ];
        let mut keys = HashSet::new();
        for &(raw, expected) in cases {
            let name = file_name(raw, Encoding::Primary).unwrap();
            assert_eq!(name, expected);
            assert!(keys.insert(name.to_ascii_lowercase()));
        }
        // Every high byte has a distinct representation.
        let mut keys = HashSet::new();
        for byte in 128..=255u8 {
            assert!(keys.insert(file_name(&[b'X', byte], Encoding::Primary).unwrap()));
        }
    }

    #[test]
    fn primary_legacy_name_does_not_bypass_path_validation() {
        for raw in [b"../X\xff".as_slice(), b"X\xff\\Y", b"X\xff:Y", b"X\xff\x00Y", b"X\xff\x01Y"] {
            assert!(file_name(raw, Encoding::Primary).is_err());
        }
    }

    #[test]
    fn legacy_directory_and_files_do_not_block_primary_inventory() {
        let mut iso = image();
        let directory = make_record(b"VID\x8eO", 22, 2048, true);
        let root = [
            make_record(&[0], 20, 2048, true),
            make_record(b"JEWELS.EXE;1", 21, 100, false),
            directory,
        ].concat();
        iso[20*2048..21*2048].fill(0);
        iso[20*2048..20*2048+root.len()].copy_from_slice(&root);
        let legacy = [
            make_record(b"CAF\xe9.DLL;1", 23, 100, false),
            make_record(b"CAF%E9.DLL;1", 23, 100, false),
        ].concat();
        iso[22*2048..23*2048].fill(0);
        iso[22*2048..22*2048+legacy.len()].copy_from_slice(&legacy);
        let files = inspect(&mut Cursor::new(iso)).unwrap();
        assert_eq!(files.len(), 3);
        assert!(files.iter().any(|f| f.path == "JEWELS.EXE"));
        assert!(files.iter().any(|f| f.path == "VID%8EO/CAF%E9.DLL"));
        assert!(files.iter().any(|f| f.path == "VID%8EO/CAF%25E9.DLL"));
    }

    #[test]
    fn rejects_invalid_names() {
        assert!(file_name(b"../escape", Encoding::Primary).is_err());
        assert!(file_name(b"X\\Y", Encoding::Primary).is_err());
        assert_eq!(file_name(b"README.;1", Encoding::Primary).unwrap(), "README");
    }
}
