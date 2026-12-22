//! Extract the locally owned Oracle logo from the Director 4 "About BOX" cast.
//! No bitmap, palette, or game bytes are compiled into JOTOFix.
use std::fs::{self, File, OpenOptions};
use std::io::{self, Read, Write};
use std::path::Path;

const WIDTH: usize = 640;
const HEIGHT: usize = 320;
const X: usize = 412;
const Y: usize = 45;
const W: usize = 73;
const H: usize = 42;
pub const SIZE: usize = 80;
const ICON_SIZES: [usize; 7] = [16, 24, 32, 48, 64, 128, 256];
const SOURCE: &str = "cipher/shared.dxr";

fn invalid(message: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, format!("Oracle icon: {message}"))
}
fn bytes(data: &[u8], offset: usize, n: usize) -> io::Result<&[u8]> {
    let end = offset.checked_add(n).ok_or_else(|| invalid("overflow"))?;
    data.get(offset..end).ok_or_else(|| invalid("truncated resource"))
}
fn be16(data: &[u8], offset: usize) -> io::Result<usize> {
    Ok(u16::from_be_bytes(bytes(data, offset, 2)?.try_into().unwrap()) as usize)
}
fn be32(data: &[u8], offset: usize) -> io::Result<usize> {
    Ok(u32::from_be_bytes(bytes(data, offset, 4)?.try_into().unwrap()) as usize)
}
fn chunk<'a>(data: &'a [u8], offset: usize, tag: &[u8; 4]) -> io::Result<&'a [u8]> {
    if bytes(data, offset, 4)? != tag {
        return Err(invalid("unexpected chunk type"));
    }
    let len = be32(data, offset + 4)?;
    bytes(data, offset + 8, len)
}
struct Riff<'a> {
    data: &'a [u8],
    map: &'a [u8],
    start: usize,
    row: usize,
    count: usize,
}
impl<'a> Riff<'a> {
    fn new(data: &'a [u8]) -> io::Result<Self> {
        if bytes(data, 0, 4)? != b"RIFX" || bytes(data, 8, 4)? != b"MV93"
            || be32(data, 4)? != data.len().saturating_sub(8)
            || bytes(data, 12, 4)? != b"imap" {
            return Err(invalid("not a Director 4 movie"));
        }
        let map = chunk(data, be32(data, 24)?, b"mmap")?;
        let start = be16(map, 0)?;
        let row = be16(map, 2)?;
        let count = be32(map, 4)?;
        if start < 24 || row < 20 || row > 256 || count > 100_000 {
            return Err(invalid("unsupported resource map"));
        }
        bytes(map, start, row * count)?;
        Ok(Self { data, map, start, row, count })
    }
    fn entry(&self, index: usize) -> io::Result<&'a [u8]> {
        // Reject out-of-range references before calculating or reading offsets.
        if index >= self.count { return Err(invalid("invalid resource index")); }
        bytes(self.map, self.start + self.row * index, self.row)
    }
    fn resource(&self, index: usize, tag: &[u8; 4]) -> io::Result<&'a [u8]> {
        let row = self.entry(index)?;
        if bytes(row, 0, 4)? != tag { return Err(invalid("resource type mismatch")); }
        let resource = chunk(self.data, be32(row, 8)?, tag)?;
        if resource.len() != be32(row, 4)? { return Err(invalid("resource size mismatch")); }
        Ok(resource)
    }
    fn first(&self, tag: &[u8; 4]) -> io::Result<&'a [u8]> {
        for i in 0..self.count {
            if bytes(self.entry(i)?, 0, 4)? == tag { return self.resource(i, tag); }
        }
        Err(invalid("missing resource"))
    }
    fn child(&self, parent: usize, tag: &[u8; 4]) -> io::Result<&'a [u8]> {
        let keys = self.first(b"KEY*")?;
        if be16(keys, 0)? != 12 || be16(keys, 2)? != 12 {
            return Err(invalid("unsupported key map"));
        }
        let used = be32(keys, 8)?;
        if used > 100_000 { return Err(invalid("oversized key map")); }
        bytes(keys, 12, used * 12)?;
        for i in 0..used {
            let at = 12 + i * 12;
            if bytes(keys, at + 8, 4)? != tag { continue; }
            let a = be32(keys, at)?;
            let b = be32(keys, at + 4)?;
            if b == parent { return self.resource(a, tag); }
            if a == parent { return self.resource(b, tag); }
        }
        Err(invalid("missing cast child"))
    }
    fn cast(&self, id: usize) -> io::Result<(usize, &'a [u8])> {
        let first = be16(self.first(b"VWCF")?, 12)?;
        let slot = id.checked_sub(first).ok_or_else(|| invalid("invalid cast id"))?;
        let index = be32(self.first(b"CAS*")?, slot * 4)?;
        if index == 0 { return Err(invalid("empty cast member")); }
        Ok((index, self.resource(index, b"CASt")?))
    }
}
fn check_cast<'a>(raw: &'a [u8], kind: u8, name: &[u8]) -> io::Result<&'a [u8]> {
    let size = be16(raw, 0)?;
    let info_size = be32(raw, 2)?;
    if size < 1 || bytes(raw, 6, 1)?[0] != kind { return Err(invalid("unexpected cast type")); }
    let props = if size == 1 { bytes(raw, 7, 0)? } else { bytes(raw, 8, size - 2)? };
    let info = bytes(raw, 6 + size, info_size)?;
    let offset = be32(info, 0)?;
    let count = be16(info, offset)?;
    if !(2..=64).contains(&count) { return Err(invalid("invalid cast info")); }
    let table = bytes(info, offset + 2, (count + 1) * 4)?;
    let start = be32(table, 4)?;
    let end = be32(table, 8)?;
    let area = bytes(info, offset + 2 + table.len(), info.len().saturating_sub(offset + 2 + table.len()))?;
    let field = bytes(area, start, end.checked_sub(start).ok_or_else(|| invalid("invalid cast name"))?)?;
    if field.first().copied().map(usize::from) != Some(name.len())
        || bytes(field, 1, name.len())? != name {
        return Err(invalid("unexpected cast name"));
    }
    Ok(props)
}
fn unpack_bitd(raw: &[u8], need: usize) -> io::Result<Vec<u8>> {
    if raw.len() == need { return Ok(raw.to_vec()); }
    let mut out = Vec::with_capacity(need);
    let mut pos = 0;
    while pos < raw.len() {
        let ctl = raw[pos] as usize;
        pos += 1;
        let n = if ctl >= 128 { 257 - ctl } else { ctl + 1 };
        if n > need - out.len() { return Err(invalid("bitmap expands beyond its dimensions")); }
        if ctl >= 128 {
            let value = bytes(raw, pos, 1)?[0];
            pos += 1;
            out.resize(out.len() + n, value);
        } else {
            out.extend_from_slice(bytes(raw, pos, n)?);
            pos += n;
        }
    }
    if out.len() != need { return Err(invalid("short bitmap")); }
    Ok(out)
}

fn extract(data: &[u8]) -> io::Result<Vec<u8>> {
    let riff = Riff::new(data)?;
    let (bitmap_id, bitmap_cast) = riff.cast(1000)?;
    let props = check_cast(bitmap_cast, 1, b"About BOX")?;
    // The verified French 2.00 edition's original, indexed, 640x320 drawing.
    if be16(props, 0)? & 0x0fff != WIDTH
        || be16(props, 6)?.checked_sub(be16(props, 2)?) != Some(HEIGHT)
        || be16(props, 8)?.checked_sub(be16(props, 4)?) != Some(WIDTH)
        || bytes(props, 23, 1)?[0] != 8 || be16(props, 24)? != 999 {
        return Err(invalid("unexpected About BOX geometry or palette"));
    }
    let (palette_id, palette_cast) = riff.cast(999)?;
    check_cast(palette_cast, 4, b"About Palette")?;
    let palette = riff.child(palette_id, b"CLUT")?;
    if palette.len() != 256 * 6 { return Err(invalid("expected a 256-entry palette")); }
    let indices = unpack_bitd(riff.child(bitmap_id, b"BITD")?, WIDTH * HEIGHT)?;
    let mut rgba = vec![0u8; SIZE * SIZE * 4];
    // Center the original 73x42 face without stretching or changing colors.
    // Outside the first/last nonblack pixel of each row is background; black
    // facial detail within the silhouette stays opaque.
    for y in 0..H {
        let row = &indices[(Y+y)*WIDTH+X..(Y+y)*WIDTH+X+W];
        let rgb = |i: u8| {
            let at = usize::from(i) * 6;
            [palette[at], palette[at+2], palette[at+4]]
        };
        let Some(left) = row.iter().position(|&i| rgb(i) != [0,0,0]) else { continue; };
        let right = row.iter().rposition(|&i| rgb(i) != [0,0,0]).unwrap();
        for x in left..=right {
            let pixel = ((y+(SIZE-H)/2)*SIZE + x+(SIZE-W)/2)*4;
            rgba[pixel..pixel+3].copy_from_slice(&rgb(row[x]));
            rgba[pixel+3] = 255;
        }
    }
    let solid = rgba.chunks_exact(4).filter(|p| p[3] != 0).count();
    // Reject blank or unrelated images instead of showing an arbitrary crop.
    if !(500..=W*H).contains(&solid) { return Err(invalid("logo silhouette not found")); }
    Ok(rgba)
}

pub fn read(game: &Path) -> io::Result<Vec<u8>> {
    let f = File::open(game.join(SOURCE))?;
    if f.metadata()?.len() > 64*1024*1024 { return Err(invalid("oversized movie")); }
    let mut data = Vec::new();
    f.take(64*1024*1024+1).read_to_end(&mut data)?;
    if data.len() > 64*1024*1024 { return Err(invalid("oversized movie")); }
    extract(&data)
}

fn be(out: &mut Vec<u8>, value: u32) { out.extend(value.to_be_bytes()); }
fn le(out: &mut Vec<u8>, value: u32) { out.extend(value.to_le_bytes()); }
fn le16(out: &mut Vec<u8>, value: u16) { out.extend(value.to_le_bytes()); }
fn crc32(data: &[u8]) -> u32 {
    let mut crc = !0u32;
    for &byte in data {
        crc ^= u32::from(byte);
        for _ in 0..8 { crc = (crc >> 1) ^ (0xedb88320 & 0u32.wrapping_sub(crc & 1)); }
    }
    !crc
}
fn png_chunk(out: &mut Vec<u8>, kind: &[u8;4], data: &[u8]) {
    be(out, data.len() as u32);
    let start = out.len();
    out.extend(kind);
    out.extend(data);
    let crc = crc32(&out[start..]);
    be(out, crc);
}
fn png(rgba: &[u8]) -> Vec<u8> {
    let mut scan = Vec::with_capacity(SIZE * (SIZE*4+1));
    for row in rgba.chunks_exact(SIZE*4) { scan.push(0); scan.extend(row); }
    // A single stored DEFLATE block (under 65535 bytes). No new dependencies.
    let len = scan.len() as u16;
    let mut zlib = vec![0x78, 0x01, 0x01];
    le16(&mut zlib, len); le16(&mut zlib, !len);
    zlib.extend(&scan);
    let (mut a, mut b) = (1u32, 0u32);
    for value in scan { a = (a+u32::from(value))%65521; b = (b+a)%65521; }
    be(&mut zlib, (b<<16)|a);
    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    let mut header = Vec::new();
    be(&mut header, SIZE as u32); be(&mut header, SIZE as u32);
    header.extend([8,6,0,0,0]);
    png_chunk(&mut out, b"IHDR", &header);
    png_chunk(&mut out, b"IDAT", &zlib);
    png_chunk(&mut out, b"IEND", &[]);
    out
}

// 32-bit Windows DIB images, with alpha and a compatibility AND mask.
// Nearest-neighbor scaling preserves the original 1995 pixel art.
pub fn icon_entries(rgba: &[u8]) -> Vec<(usize, Vec<u8>)> {
    ICON_SIZES.iter().map(|&size| {
        let mut dib = Vec::new();
        le(&mut dib, 40); le(&mut dib, size as u32); le(&mut dib, (size*2) as u32);
        le16(&mut dib, 1); le16(&mut dib, 32);
        let mask_pitch = ((size+31)/32)*4;
        for v in [0, (size*size*4+mask_pitch*size) as u32, 0, 0, 0, 0] { le(&mut dib, v); }
        let mut masks = vec![0u8; mask_pitch*size];
        for y in 0..size {
            for x in 0..size {
                let sy = (size-1-y)*SIZE/size;
                let sx = x*SIZE/size;
                let p = &rgba[(sy*SIZE+sx)*4..][..4];
                dib.extend([p[2],p[1],p[0],p[3]]);
                if p[3] == 0 { masks[y*mask_pitch+x/8] |= 0x80>>(x%8); }
            }
        }
        dib.extend(masks);
        (size, dib)
    }).collect()
}
pub fn ico(entries: &[(usize, Vec<u8>)]) -> Vec<u8> {
    let mut out = Vec::new();
    le16(&mut out, 0); le16(&mut out, 1); le16(&mut out, entries.len() as u16);
    let mut offset = 6+entries.len()*16;
    for (size, data) in entries {
        out.extend([*size as u8,*size as u8,0,0]);
        le16(&mut out,1); le16(&mut out,32); le(&mut out,data.len() as u32); le(&mut out,offset as u32);
        offset += data.len();
    }
    for (_, data) in entries { out.extend(data); }
    out
}

fn write_if_changed(path: &Path, data: &[u8]) -> io::Result<()> {
    match fs::symlink_metadata(path) {
        Ok(m) if m.is_file() && !m.file_type().is_symlink() => {
            if m.len() == data.len() as u64 && fs::read(path)? == data { return Ok(()); }
            fs::write(path, data)
        }
        Ok(_) => Err(invalid("icon output is not a regular file")),
        Err(e) if e.kind() == io::ErrorKind::NotFound =>
            OpenOptions::new().create_new(true).write(true).open(path)?.write_all(data),
        Err(e) => Err(e),
    }
}
pub fn prepare(game: &Path, state: &Path) -> io::Result<()> {
    let rgba = read(game)?;
    match fs::symlink_metadata(state) {
        Ok(m) if m.is_dir() && !m.file_type().is_symlink() => {},
        Ok(_) => return Err(invalid("state/ is not a regular directory")),
        Err(e) if e.kind() == io::ErrorKind::NotFound => fs::create_dir(state)?,
        Err(e) => return Err(e),
    }
    write_if_changed(&state.join("oracle-icon.rgba"), &rgba)?;
    write_if_changed(&state.join("JOTOFix.png"), &png(&rgba))?;
    write_if_changed(&state.join("JOTOFix.ico"), &ico(&icon_entries(&rgba)))?;
    println!("oracle_icon=extracted source={SOURCE} cast=1000 palette=999 artwork={W}x{H} canvas={SIZE}x{SIZE}");
    Ok(())
}

#[cfg(windows)]
pub fn personalize(root: &Path) -> io::Result<()> {
    use std::ffi::c_void;
    use std::os::windows::ffi::OsStrExt;
    #[link(name = "kernel32")]
    extern "system" {
        fn BeginUpdateResourceW(file: *const u16, delete_existing: i32) -> *mut c_void;
        fn UpdateResourceW(handle: *mut c_void, kind: *const u16, name: *const u16,
            lang: u16, data: *const c_void, len: u32) -> i32;
        fn EndUpdateResourceW(handle: *mut c_void, discard: i32) -> i32;
    }
    let rgba = read(&root.join("game"))?;
    let entries = icon_entries(&rgba);
    let source = std::env::current_exe()?;
    let output = root.join("JOTOFix-Oracle.exe");
    // A running Windows executable cannot safely replace its own resources.
    // Exclusive creation of a sibling copy leaves the original untouched.
    let mut src = File::open(source)?;
    let mut dst = OpenOptions::new().create_new(true).write(true).open(&output)?;
    let copy_result = io::copy(&mut src, &mut dst).and_then(|_| dst.sync_all());
    drop(dst);
    if let Err(e) = copy_result { let _ = fs::remove_file(&output); return Err(e); }
    let wide: Vec<u16> = output.as_os_str().encode_wide().chain(Some(0)).collect();
    let result = (|| {
        let handle = unsafe { BeginUpdateResourceW(wide.as_ptr(), 0) };
        if handle.is_null() { return Err(io::Error::last_os_error()); }
        let set = |kind: usize, id: usize, data: &[u8]| -> io::Result<()> {
            let ok = unsafe { UpdateResourceW(handle, kind as *const u16, id as *const u16,
                0x0409, data.as_ptr().cast(), data.len() as u32) };
            if ok == 0 { Err(io::Error::last_os_error()) } else { Ok(()) }
        };
        let mut group = Vec::new();
        le16(&mut group, 0); le16(&mut group, 1); le16(&mut group, entries.len() as u16);
        let edit = (|| {
            for (i,(size, data)) in entries.iter().enumerate() {
                let id = 20000+i;
                set(3,id,data)?;
                group.extend([*size as u8,*size as u8,0,0]);
                le16(&mut group,1); le16(&mut group,32);
                le(&mut group,data.len() as u32); le16(&mut group,id as u16);
            }
            set(14,1001,&group)
        })();
        if let Err(e) = edit { unsafe { EndUpdateResourceW(handle, 1); } return Err(e); }
        if unsafe { EndUpdateResourceW(handle, 0) } == 0 { return Err(io::Error::last_os_error()); }
        Ok(())
    })();
    if let Err(e) = result { let _ = fs::remove_file(&output); return Err(e); }
    println!("personalized_executable={}", output.display());
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    // Minimal synthetic Director movie with the expected layout and entirely
    // artificial pixels. This fixture contains no game assets.
    fn synthetic_movie() -> Vec<u8> {
        fn cast(kind: u8, name: &[u8], props: &[u8]) -> Vec<u8> {
            let mut info = vec![0u8;20];
            info[..4].copy_from_slice(&20u32.to_be_bytes());
            info.extend(2u16.to_be_bytes());
            be(&mut info,0); be(&mut info,0); be(&mut info,(name.len()+1) as u32);
            info.push(name.len() as u8); info.extend(name);
            let mut out = Vec::new();
            let size = if kind == 4 {1} else {2+props.len()};
            out.extend((size as u16).to_be_bytes()); be(&mut out,info.len() as u32);
            out.push(kind);
            if kind != 4 { out.push(0); out.extend(props); }
            out.extend(info); out
        }
        let mut keys = Vec::new();
        keys.extend(12u16.to_be_bytes()); keys.extend(12u16.to_be_bytes());
        be(&mut keys,2); be(&mut keys,2);
        for (child,parent,tag) in [(6,4,b"CLUT"),(7,5,b"BITD")] {
            be(&mut keys,child); be(&mut keys,parent); keys.extend(tag);
        }
        let mut cfg = vec![0;80];
        cfg[12..14].copy_from_slice(&999u16.to_be_bytes());
        let mut cas = Vec::new();
        be(&mut cas,4); be(&mut cas,5);
        let mut props = vec![0;26];
        props[0..2].copy_from_slice(&(WIDTH as u16).to_be_bytes());
        props[6..8].copy_from_slice(&(HEIGHT as u16).to_be_bytes());
        props[8..10].copy_from_slice(&(WIDTH as u16).to_be_bytes());
        props[23]=8;props[24..26].copy_from_slice(&999u16.to_be_bytes());
        let mut palette=vec![0;1536];
        palette[6]=100;palette[8]=50;palette[10]=25;
        let mut pixels=vec![0;WIDTH*HEIGHT];
        for y in 1..31 {
            for x in 2..22 { pixels[(Y+y)*WIDTH+X+x] = 1; }
        }
        // A black eye/detail inside the colored synthetic shape.
        pixels[(Y+2)*WIDTH+X+4]=0;
        let resources = [(b"KEY*",keys),(b"VWCF",cfg),(b"CAS*",cas),
            (b"CASt",cast(4,b"About Palette",&[])),(b"CASt",cast(1,b"About BOX",&props)),
            (b"CLUT",palette),(b"BITD",pixels)];
        let mut out = b"RIFX\0\0\0\0MV93imap".to_vec();
        be(&mut out,24);
        be(&mut out,1);be(&mut out,44);
        out.resize(44,0);
        out.extend(b"mmap");be(&mut out,184);
        let map=out.len();
        out.extend(24u16.to_be_bytes());out.extend(20u16.to_be_bytes());
        be(&mut out,8);be(&mut out,8);
        out.resize(map+184,0);
        for (i,(tag,data)) in resources.iter().enumerate() {
            let entry=map+24+(i+1)*20;
            let at=out.len();
            out[entry..entry+4].copy_from_slice(*tag);
            out[entry+4..entry+8].copy_from_slice(&(data.len() as u32).to_be_bytes());
            out[entry+8..entry+12].copy_from_slice(&(at as u32).to_be_bytes());
            out.extend(*tag);be(&mut out,data.len() as u32);out.extend(data);
        }
        let len=(out.len()-8) as u32;
        out[4..8].copy_from_slice(&len.to_be_bytes());
        out
    }
    #[test]
    fn synthetic_director_bitmap_keeps_black_details_and_clears_background() {
        let data=synthetic_movie();
        let pixels=extract(&data).unwrap();
        let pixel=|x:usize,y:usize| &pixels[((y+(SIZE-H)/2)*SIZE+x+(SIZE-W)/2)*4..][..4];
        assert_eq!(pixel(2,1), &[100,50,25,255]);
        assert_eq!(pixel(4,2), &[0,0,0,255]);
        assert_eq!(pixel(0,1), &[0,0,0,0]);
        assert_eq!(pixels.len(),SIZE*SIZE*4);
        assert!(extract(&data[..data.len()-1]).is_err());
    }
    #[cfg(windows)]
    #[test]
    fn windows_personalization_updates_a_copy_without_overwriting() {
        use std::{ffi::c_void, os::windows::ffi::OsStrExt};
        #[link(name="kernel32")]
        extern "system" {
            fn LoadLibraryExW(file:*const u16, reserved:*mut c_void, flags:u32)->*mut c_void;
            fn FindResourceW(module:*mut c_void, name:*const u16, kind:*const u16)->*mut c_void;
            fn FreeLibrary(module:*mut c_void)->i32;
        }
        let root=std::env::temp_dir().join(format!("jotofix-icon-test-{}-{}",std::process::id(),
            std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        fs::create_dir_all(root.join("game/cipher")).unwrap();
        fs::write(root.join("game").join(SOURCE),synthetic_movie()).unwrap();
        personalize(&root).unwrap();
        let output=root.join("JOTOFix-Oracle.exe");
        let wide:Vec<u16>=output.as_os_str().encode_wide().chain(Some(0)).collect();
        let module=unsafe { LoadLibraryExW(wide.as_ptr(),std::ptr::null_mut(),2) };
        assert!(!module.is_null());
        for (kind,id) in std::iter::once((14usize,1001usize))
            .chain((20000..20007).map(|id|(3,id))) {
            assert!(!unsafe { FindResourceW(module,id as *const u16,kind as *const u16) }.is_null());
        }
        assert_ne!(unsafe { FreeLibrary(module) },0);
        assert_eq!(personalize(&root).unwrap_err().kind(),io::ErrorKind::AlreadyExists);
        fs::remove_dir_all(root).unwrap();
    }
    #[test]
    fn packbits_is_bounded_and_exact() {
        assert_eq!(unpack_bitd(&[0x82,7,0,9],128).unwrap(), [vec![7;127],vec![9]].concat());
        assert_eq!(unpack_bitd(&[1,2,3],3).unwrap(), [1,2,3]);
        assert!(unpack_bitd(&[0x82,7],4).is_err());
        assert!(unpack_bitd(&[0x82],128).is_err());
        assert!(extract(b"RIFX").is_err());
    }
    #[test]
    fn icon_files_have_expected_headers_and_dimensions() {
        let mut rgba=vec![0;SIZE*SIZE*4];
        rgba[(SIZE/2*SIZE+SIZE/2)*4..][..4].copy_from_slice(&[50,100,150,255]);
        let png=png(&rgba);
        assert_eq!(&png[..8], b"\x89PNG\r\n\x1a\n");
        assert_eq!(be32(&png,16).unwrap(),SIZE);
        assert_eq!(be32(&png,20).unwrap(),SIZE);
        let entries=icon_entries(&rgba);
        let result=ico(&entries);
        assert_eq!(&result[..6], &[0,0,1,0,7,0]);
        for (i,(size,dib)) in entries.iter().enumerate() {
            assert_eq!(u32::from_le_bytes(dib[4..8].try_into().unwrap()),*size as u32);
            assert_eq!(u32::from_le_bytes(dib[8..12].try_into().unwrap()),(*size*2) as u32);
            let dir=6+i*16;
            let offset=u32::from_le_bytes(result[dir+12..dir+16].try_into().unwrap()) as usize;
            assert_eq!(&result[offset..offset+dib.len()],dib.as_slice());
        }
    }
}
