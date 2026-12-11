//! Read-only Win16 import inventory (NE module references and segment fixups).
use std::collections::BTreeSet;
use std::io;

#[derive(Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Symbol {
    Ordinal(u16),
    Name(String),
}

#[derive(Debug)]
pub struct Imports {
    pub modules: Vec<String>,
    pub symbols: BTreeSet<(String, Symbol)>,
}

fn invalid(message: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message)
}

fn bytes(data: &[u8], at: usize, n: usize) -> io::Result<&[u8]> {
    let end = at.checked_add(n).ok_or_else(|| invalid("NE offset overflow"))?;
    data.get(at..end).ok_or_else(|| invalid("Truncated NE table"))
}

fn word(data: &[u8], at: usize) -> io::Result<u16> {
    Ok(u16::from_le_bytes(bytes(data, at, 2)?.try_into().unwrap()))
}

fn name(data: &[u8], at: usize) -> io::Result<String> {
    let len = bytes(data, at, 1)?[0] as usize;
    let raw = bytes(data, at + 1, len)?;
    if raw.is_empty() || !raw.iter().all(|b| b.is_ascii_graphic()) {
        return Err(invalid("Invalid NE import name"));
    }
    Ok(String::from_utf8_lossy(raw).into_owned())
}

pub fn inspect(data: &[u8]) -> io::Result<Option<Imports>> {
    if !data.starts_with(b"MZ") || data.len() < 64 {
        return Ok(None);
    }
    let h = u32::from_le_bytes(data[60..64].try_into().unwrap()) as usize;
    if data.get(h..h.saturating_add(2)) != Some(b"NE") {
        return Ok(None);
    }
    let header = bytes(data, h, 64)?;
    let segment_count = usize::from(word(header, 0x1c)?);
    let module_count = usize::from(word(header, 0x1e)?);
    let segments = h.checked_add(usize::from(word(header, 0x22)?)).ok_or_else(|| invalid("NE offset overflow"))?;
    let refs = h.checked_add(usize::from(word(header, 0x28)?)).ok_or_else(|| invalid("NE offset overflow"))?;
    let names = h.checked_add(usize::from(word(header, 0x2a)?)).ok_or_else(|| invalid("NE offset overflow"))?;
    let shift = word(header, 0x32)?;
    if shift > 16 {
        return Err(invalid("Unsupported NE alignment"));
    }
    bytes(data, refs, module_count * 2)?;
    bytes(data, segments, segment_count * 8)?;
    let mut modules = Vec::new();
    for index in 0..module_count {
        let offset = usize::from(word(data, refs + index * 2)?);
        modules.push(name(data, names.checked_add(offset).ok_or_else(|| invalid("NE offset overflow"))?)?);
    }
    let mut symbols = BTreeSet::new();
    for index in 0..segment_count {
        let at = segments + index * 8;
        let sector = usize::from(word(data, at)?);
        let len = usize::from(word(data, at + 2)?);
        let flags = word(data, at + 4)?;
        if flags & 0x0100 == 0 || sector == 0 {
            continue;
        }
        let start = sector.checked_mul(1usize << shift).ok_or_else(|| invalid("NE segment overflow"))?;
        let size = if len == 0 { 65536 } else { len };
        let reloc = start.checked_add(size).ok_or_else(|| invalid("NE segment overflow"))?;
        let count = usize::from(word(data, reloc)?);
        let records = bytes(data, reloc + 2, count * 8)?;
        for rec in records.chunks_exact(8) {
            let kind = rec[1] & 3;
            if kind != 1 && kind != 2 {
                continue;
            }
            let module = usize::from(word(rec, 4)?);
            let module_name = modules.get(module.checked_sub(1).ok_or_else(|| invalid("Invalid NE module index"))?)
                .ok_or_else(|| invalid("Invalid NE module index"))?;
            let target = word(rec, 6)?;
            let symbol = if kind == 1 {
                Symbol::Ordinal(target)
            } else {
                Symbol::Name(name(data, names.checked_add(usize::from(target)).ok_or_else(|| invalid("NE offset overflow"))?)?)
            };
            symbols.insert((module_name.clone(), symbol));
        }
    }
    Ok(Some(Imports { modules, symbols }))
}

#[cfg(test)]
mod tests {
    use super::*;
    fn put(data: &mut [u8], at: usize, n: u16) {
        data[at..at + 2].copy_from_slice(&n.to_le_bytes());
    }
    fn example() -> Vec<u8> {
        let mut data = vec![0; 512];
        data[..2].copy_from_slice(b"MZ");
        data[60..64].copy_from_slice(&64u32.to_le_bytes());
        data[64..66].copy_from_slice(b"NE");
        put(&mut data, 64 + 0x1c, 1);
        put(&mut data, 64 + 0x1e, 1);
        put(&mut data, 64 + 0x22, 64);
        put(&mut data, 64 + 0x28, 72);
        put(&mut data, 64 + 0x2a, 74);
        put(&mut data, 64 + 0x32, 4);
        put(&mut data, 128, 16);
        put(&mut data, 130, 16);
        put(&mut data, 132, 0x0100);
        data[138..150].copy_from_slice(b"\x06QTIMEW\x04PLAY");
        put(&mut data, 272, 2);
        data[275] = 1;
        put(&mut data, 278, 1);
        put(&mut data, 280, 42);
        data[283] = 2;
        put(&mut data, 286, 1);
        put(&mut data, 288, 7);
        data
    }
    #[test]
    fn imports_by_name_and_ordinal() {
        let imports = inspect(&example()).unwrap().unwrap();
        assert_eq!(imports.modules, vec!["QTIMEW".to_owned()]);
        assert!(imports.symbols.contains(&("QTIMEW".to_owned(), Symbol::Ordinal(42))));
        assert!(imports.symbols.contains(&("QTIMEW".to_owned(), Symbol::Name("PLAY".to_owned()))));
    }
    #[test]
    fn invalid_module_index() {
        let mut data = example();
        put(&mut data, 278, 2);
        assert!(inspect(&data).is_err());
    }
    #[test]
    fn non_ne() {
        assert!(inspect(b"not an executable").unwrap().is_none());
    }
    #[test]
    fn truncated_relocations() {
        let mut data = example();
        data.truncate(280);
        assert!(inspect(&data).is_err());
    }
}
