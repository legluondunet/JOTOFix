//! A bounded view of a BIN data track as a contiguous 2048-byte-block stream.

use std::io::{self, BufRead, BufReader, Read, Seek, SeekFrom, Take};

const BLOCK: usize = 2048;
const RAW: usize = 2352;
const SYNC: [u8; 12] = [0, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 0];

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub(crate) enum Mode {
    Mode1Raw,
    Mode2Raw,
    Mode1,
}

impl Mode {
    pub(crate) fn stride(self) -> u64 {
        match self {
            Self::Mode1Raw | Self::Mode2Raw => RAW as u64,
            Self::Mode1 => BLOCK as u64,
        }
    }

    fn offset(self) -> usize {
        match self {
            Self::Mode1Raw => 16,
            Self::Mode2Raw => 24,
            Self::Mode1 => 0,
        }
    }

    fn validate(self, sector: &[u8], index: u64) -> io::Result<()> {
        let problem = match self {
            Self::Mode1 => return Ok(()),
            _ if sector[..12] != SYNC => "invalid CD sync pattern",
            Self::Mode1Raw if sector[15] != 1 => "expected MODE1",
            Self::Mode2Raw if sector[15] != 2 => "expected MODE2",
            Self::Mode2Raw if sector[16..20] != sector[20..24] => "inconsistent XA subheaders",
            Self::Mode2Raw if sector[18] & 0x20 != 0 => "expected MODE2 Form 1, found Form 2",
            _ => return Ok(()),
        };
        Err(io::Error::new(
            io::ErrorKind::InvalidData,
            format!("BIN sector {index}: {problem}"),
        ))
    }
}

pub(crate) struct SectorReader<R> {
    source: BufReader<Take<R>>,
    mode: Mode,
    first: u64,
    count: u64,
    position: u64,
    cached: Option<u64>,
    sector: [u8; RAW],
}

impl<R: Read + Seek> SectorReader<R> {
    pub(crate) fn new(
        inner: R,
        mode: Mode,
        first_sector: u64,
        sector_count: u64,
    ) -> io::Result<Self> {
        // This also bounds the logical length, since every stride is >= BLOCK.
        first_sector
            .checked_add(sector_count)
            .and_then(|end| end.checked_mul(mode.stride()))
            .ok_or_else(|| {
                io::Error::new(io::ErrorKind::InvalidInput, "BIN track range overflow")
            })?;

        Ok(Self {
            source: BufReader::with_capacity(32 * mode.stride() as usize, inner.take(0)),
            mode,
            first: first_sector,
            count: sector_count,
            position: 0,
            cached: None,
            sector: [0; RAW],
        })
    }

    fn load(&mut self, index: u64) -> io::Result<()> {
        if self.cached == Some(index) {
            return Ok(());
        }
        let stride = self.mode.stride();
        let physical = self.first + index;
        // Invalidate before any fallible operation. After a short sector or a
        // validation failure, a retry must reposition and read the same sector.
        if self.cached.take().map(|n| n + 1) != Some(index) {
            // Discard read-ahead before moving the underlying cursor. Take lies
            // inside BufReader so even read-ahead cannot reach the next track.
            self.source.consume(self.source.buffer().len());
            let source = self.source.get_mut();
            source.get_mut().seek(SeekFrom::Start(physical * stride))?;
            source.set_limit((self.count - index) * stride);
        }

        let bytes = &mut self.sector[..stride as usize];
        self.source.read_exact(bytes)?;
        self.mode.validate(bytes, physical)?;
        self.cached = Some(index);
        Ok(())
    }
}

impl<R: Read + Seek> Read for SectorReader<R> {
    fn read(&mut self, out: &mut [u8]) -> io::Result<usize> {
        let mut written = 0;
        while written < out.len() {
            let index = self.position / BLOCK as u64;
            if index >= self.count {
                break;
            }
            if let Err(error) = self.load(index) {
                // Preserve a valid prefix. The next read retries at the failure.
                if written == 0 {
                    return Err(error);
                }
                break;
            }
            let within = (self.position % BLOCK as u64) as usize;
            let start = self.mode.offset() + within;
            let n = (BLOCK - within).min(out.len() - written);
            out[written..written + n].copy_from_slice(&self.sector[start..start + n]);
            self.position += n as u64;
            written += n;
        }
        Ok(written)
    }
}

impl<R: Read + Seek> Seek for SectorReader<R> {
    fn seek(&mut self, from: SeekFrom) -> io::Result<u64> {
        let end = i128::from(self.count) * BLOCK as i128;
        let position = match from {
            SeekFrom::Start(n) => i128::from(n),
            SeekFrom::Current(n) => i128::from(self.position) + i128::from(n),
            SeekFrom::End(n) => end + i128::from(n),
        };
        if !(0..=end).contains(&position) {
            return Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                "seek outside BIN data track",
            ));
        }
        self.position = position as u64;
        Ok(self.position)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Cursor, ErrorKind};

    fn sector(mode: Mode, fill: u8) -> Vec<u8> {
        let mut bytes = vec![0xee; mode.stride() as usize];
        let start = match mode {
            Mode::Mode1 => 0,
            Mode::Mode1Raw => {
                bytes[..12].copy_from_slice(&SYNC);
                bytes[15] = 1;
                16
            }
            Mode::Mode2Raw => {
                bytes[..12].copy_from_slice(&SYNC);
                bytes[15] = 2;
                bytes[16..24].copy_from_slice(&[1, 2, 8, 0, 1, 2, 8, 0]);
                24
            }
        };
        bytes[start..start + BLOCK].fill(fill);
        bytes
    }

    #[test]
    fn all_modes_skip_headers_trailers_and_other_tracks() -> io::Result<()> {
        for mode in [Mode::Mode1, Mode::Mode1Raw, Mode::Mode2Raw] {
            let mut disc = vec![0; mode.stride() as usize];
            disc.extend(sector(mode, 11));
            disc.extend(sector(mode, 22));
            disc.extend(sector(mode, 33));
            let mut reader = SectorReader::new(Cursor::new(disc), mode, 1, 2)?;
            assert_eq!(reader.seek(SeekFrom::Start(2046))?, 2046);
            let mut buf = [0; 5];
            reader.read_exact(&mut buf)?;
            assert_eq!(buf, [11, 11, 22, 22, 22]);
            assert_eq!(reader.seek(SeekFrom::Current(-4))?, 2047);
            reader.read_exact(&mut buf)?;
            assert_eq!(buf, [11, 22, 22, 22, 22]);
            assert_eq!(reader.seek(SeekFrom::End(-2))?, 4094);
            assert_eq!(reader.read(&mut buf)?, 2);
            assert_eq!(&buf[..2], &[22, 22]);
            assert_eq!(reader.read(&mut buf)?, 0);
            assert_eq!(reader.seek(SeekFrom::End(0))?, 4096);
            assert_eq!(
                reader.source.get_ref().get_ref().position(),
                mode.stride() * 3
            );
        }
        Ok(())
    }

    #[test]
    fn corrupt_sectors_fail_only_when_read_and_do_not_advance() -> io::Result<()> {
        for (mode, at) in [
            (Mode::Mode1Raw, 0),
            (Mode::Mode1Raw, 15),
            (Mode::Mode2Raw, 11),
            (Mode::Mode2Raw, 15),
            (Mode::Mode2Raw, 20),
            (Mode::Mode2Raw, 18),
        ] {
            let mut bad = sector(mode, 2);
            bad[at] ^= 0x20;
            if at == 18 {
                bad[22] ^= 0x20; // Both XA copies indicate Form 2.
            }
            let mut disc = sector(mode, 1);
            disc.extend(bad);
            disc.extend(sector(mode, 3));
            let mut reader = SectorReader::new(Cursor::new(disc), mode, 0, 3)?;
            let mut buf = [0; BLOCK + 1];
            assert_eq!(reader.read(&mut buf)?, BLOCK);
            assert_eq!(buf[..BLOCK], [1; BLOCK]);
            assert_eq!(
                reader.read(&mut buf).unwrap_err().kind(),
                ErrorKind::InvalidData
            );
            assert_eq!(reader.stream_position()?, BLOCK as u64);
            reader.seek(SeekFrom::Start(4096))?;
            reader.read_exact(&mut buf[..1])?;
            assert_eq!(buf[0], 3);
        }
        Ok(())
    }

    #[test]
    fn truncation_is_not_a_clean_eof() -> io::Result<()> {
        for mode in [Mode::Mode1, Mode::Mode1Raw, Mode::Mode2Raw] {
            let mut disc = sector(mode, 7);
            disc.pop();
            let mut reader = SectorReader::new(Cursor::new(disc), mode, 0, 1)?;
            assert_eq!(reader.read(&mut [])?, 0);
            assert_eq!(
                reader.read(&mut [0]).unwrap_err().kind(),
                ErrorKind::UnexpectedEof
            );
            assert_eq!(reader.stream_position()?, 0);
        }
        Ok(())
    }

    #[test]
    fn rejects_overflow_and_out_of_track_seeks() -> io::Result<()> {
        for (first, count) in [(u64::MAX, 1), (0, u64::MAX / RAW as u64 + 1)] {
            let empty = Cursor::new(Vec::<u8>::new());
            assert!(SectorReader::new(empty, Mode::Mode1Raw, first, count).is_err());
        }
        let empty = Cursor::new(Vec::<u8>::new());
        let mut reader = SectorReader::new(empty, Mode::Mode1, 0, 0)?;
        for from in [
            SeekFrom::Start(u64::MAX),
            SeekFrom::End(1),
            SeekFrom::End(i64::MIN),
            SeekFrom::Current(i64::MAX),
        ] {
            assert_eq!(reader.seek(from).unwrap_err().kind(), ErrorKind::InvalidInput);
        }
        assert_eq!(reader.stream_position()?, 0);
        assert_eq!(reader.read(&mut [0])?, 0);
        Ok(())
    }

    #[test]
    fn sequential_read_uses_one_seek_and_batched_io() -> io::Result<()> {
        struct Counted {
            data: Cursor<Vec<u8>>,
            reads: usize,
            seeks: usize,
        }
        impl Read for Counted {
            fn read(&mut self, dst: &mut [u8]) -> io::Result<usize> {
                self.reads += 1;
                self.data.read(dst)
            }
        }
        impl Seek for Counted {
            fn seek(&mut self, from: SeekFrom) -> io::Result<u64> {
                self.seeks += 1;
                self.data.seek(from)
            }
        }
        let source = Counted {
            data: Cursor::new(sector(Mode::Mode1Raw, 5).repeat(70)),
            reads: 0,
            seeks: 0,
        };
        let mut reader = SectorReader::new(source, Mode::Mode1Raw, 0, 70)?;
        let mut out = Vec::new();
        reader.read_to_end(&mut out)?;
        assert_eq!(out, vec![5; 70 * BLOCK]);
        let io = reader.source.get_ref().get_ref();
        assert_eq!(io.seeks, 1);
        assert_eq!(io.reads, 3);
        Ok(())
    }
}
