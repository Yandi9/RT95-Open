//! Firmware files: Retevis's stock package, the RT95-Open patch, and the checks an image must pass.
//!
//! An [`Image`] can only be made from a [`Stock`] whose three files match Retevis's LCD V1.41 byte for byte, and,
//! for a patch, only when the result matches the fingerprints recorded in the patch.

use std::io::{Cursor, Read, Seek};
use std::path::Path;

use serde::Deserialize;
use sha2::{Digest, Sha256};

/// Where the front panel's program starts. Below it is the radio's own update program, which is never written.
pub const BASE: u32 = 0x0800_2000;
/// First address past the end of the front panel's memory.
pub const LIMIT: u32 = 0x0802_0000;
pub const BLOCK: usize = 1024;
pub const MAX_IMAGE: usize = (LIMIT - BASE) as usize;

const STOCK_CDD: (usize, &str) = (105_628, "50c00fc44b3122e54e9e6ea7273519df1b1d05f136d5313120e10d7eb5b03b84");
const STOCK_CDI: (usize, &str) = (278, "a8970f8d6327630569426936465fa40a6734fa0cf91d2f84d21354e7b5ad2b4a");
const STOCK_SPI: (usize, &str) = (10, "29f97d17af27624d43ed192dc54ed36ed41b852f684a4fc16391e483fbf90164");

const MODEL_OFFSET: usize = 0x15360;
const MODEL: &[u8] = b"RT95-P\0";
const CDI_LEN: usize = 0x104;
const SPI_LEN: usize = 2;

/// Stock bytes a patch may never replace: they keep the radio recognisable and its update paths working. The same ranges as in the rules of
/// the `retevis-rt95-firmware` patch format, by MM9PDY (Codeplug Studio).
const PROTECTED: &[(usize, usize, &str)] = &[
    (0x0000, 0x0008, "the start-up vector"),
    (0x2F1C, 0x3018, "the main board's update path"),
    (0x3074, 0x3078, "the model check"),
    (0x9108, 0x910C, "the model name"),
    (0x11E72, 0x11E76, "the computer link"),
    (0x13058, 0x13C20, "the computer link"),
    (0x150EE, 0x150F2, "the main board's update path"),
    (0x15216, 0x1521E, "the computer link"),
    (0x1522D, 0x15238, "the model and version"),
    (0x15360, 0x15367, "the model name"),
];

pub fn sha256_hex(data: &[u8]) -> String {
    Sha256::digest(data).iter().map(|b| format!("{b:02x}")).collect()
}

fn u32_at(b: &[u8], at: usize) -> u32 {
    u32::from_le_bytes([b[at], b[at + 1], b[at + 2], b[at + 3]])
}

#[derive(Clone, PartialEq, Eq)]
struct Files {
    cdd: Vec<u8>,
    cdi: Vec<u8>,
    spi: Vec<u8>,
}

/// Retevis's front-panel firmware LCD V1.41 (2023-12-02), checked byte for byte.
#[derive(Clone)]
pub struct Stock(Files);

fn is(data: &[u8], want: (usize, &str)) -> bool {
    data.len() == want.0 && sha256_hex(data) == want.1
}

fn could_be(size: usize) -> bool {
    [STOCK_CDD.0, STOCK_CDI.0, STOCK_SPI.0].contains(&size)
}

/// The files in a zip that have the size of a stock file.
fn zip_parts(reader: impl Read + Seek) -> Result<Vec<Vec<u8>>, String> {
    let mut zip = zip::ZipArchive::new(reader).map_err(|_| "This is not a zip file that can be opened.".to_string())?;
    let mut parts = Vec::new();
    for i in 0..zip.len().min(2000) {
        let Ok(f) = zip.by_index(i) else { continue };
        let size = f.size() as usize;
        if !could_be(size) {
            continue;
        }
        let mut data = Vec::with_capacity(size);
        // The declared size is only a claim, so never read past it.
        if f.take(size as u64 + 1).read_to_end(&mut data).is_ok() {
            parts.push(data);
        }
    }
    Ok(parts)
}

fn parts_of(path: &Path) -> Result<Vec<Vec<u8>>, String> {
    let ext = path.extension().and_then(|e| e.to_str()).unwrap_or("").to_ascii_lowercase();
    let cant = |e: std::io::Error| format!("The file can't be opened: {e}");
    if matches!(ext.as_str(), "cdd" | "cdi" | "spi") {
        let len = std::fs::metadata(path).map_err(cant)?.len() as usize;
        return if could_be(len) { Ok(vec![std::fs::read(path).map_err(cant)?]) } else { Ok(vec![]) };
    }
    zip_parts(std::io::BufReader::new(std::fs::File::open(path).map_err(cant)?))
}

/// Only opens what could be it: "RT95" in the name, one of the four endings and a sensible size.
fn folder_parts(dir: &Path) -> Vec<Vec<u8>> {
    let Ok(all) = std::fs::read_dir(dir) else { return vec![] };
    let mut parts = Vec::new();
    for e in all.flatten().take(5000) {
        let name = e.file_name().to_string_lossy().to_ascii_lowercase();
        if (name.contains("rt95") || name.contains("rt-95"))
            && [".zip", ".cdd", ".cdi", ".spi"].iter().any(|x| name.ends_with(x))
            && e.metadata().is_ok_and(|m| m.is_file() && m.len() < 30_000_000)
        {
            parts.extend(parts_of(&e.path()).unwrap_or_default());
        }
    }
    parts
}

impl Stock {
    pub const LABEL: &'static str = "Retevis stock LCD V1.41";

    fn from_parts(parts: impl IntoIterator<Item = Vec<u8>>) -> Result<Stock, String> {
        let (mut cdd, mut cdi, mut spi) = (None, None, None);
        for p in parts {
            if is(&p, STOCK_CDD) {
                cdd = Some(p);
            } else if is(&p, STOCK_CDI) {
                cdi = Some(p);
            } else if is(&p, STOCK_SPI) {
                spi = Some(p);
            }
        }
        match (cdd, cdi, spi) {
            (Some(cdd), Some(cdi), Some(spi)) => Ok(Stock(Files { cdd, cdi, spi })),
            (None, None, None) => Err("This file does not hold Retevis's front-panel firmware LCD V1.41.".into()),
            _ => Err("This is only a part of LCD V1.41, or a file is damaged. Retevis has it as three downloads, ending in CDD, CDI and spi. Save all three in the same folder.".into()),
        }
    }

    /// Reads the stock files out of a zip. Files are recognised by their contents, so names and folders don't matter.
    pub fn from_zip(reader: impl Read + Seek) -> Result<Stock, String> {
        Stock::from_parts(zip_parts(reader)?)
    }

    /// A zip with all three files, or any one of Retevis's downloads: a loose file, or a zip with one file in it.
    /// What is missing is looked for beside it.
    pub fn from_path(path: &Path) -> Result<Stock, String> {
        let own = parts_of(path)?;
        Stock::from_parts(own.clone()).or_else(|e| match path.parent() {
            // Only when this file is itself one of the three: another one, for the main board say, is refused.
            Some(dir) if own.iter().any(|p| is(p, STOCK_CDD) || is(p, STOCK_CDI) || is(p, STOCK_SPI)) => Stock::from_parts(own.into_iter().chain(folder_parts(dir))),
            _ => Err(e),
        })
    }

    /// All that Retevis's downloads in one folder have, taken together.
    pub fn from_folder(dir: &Path) -> Result<Stock, String> {
        Stock::from_parts(folder_parts(dir))
    }

    /// The three files as a small zip, to keep a copy on this computer.
    pub fn to_zip(&self) -> Result<Vec<u8>, String> {
        use std::io::Write;
        let mut z = zip::ZipWriter::new(Cursor::new(Vec::new()));
        let opt = zip::write::SimpleFileOptions::default();
        for (name, data) in [
            ("RT95_LCD(NG)_V1.41_20231202.CDD", &self.0.cdd),
            ("RT95_LCD(NG)_V1.41_20231202.CDI", &self.0.cdi),
            ("RT95_LCD(NG)_V1.41_20231202.spi", &self.0.spi),
        ] {
            z.start_file(name, opt).and_then(|_| Ok(z.write_all(data)?)).map_err(|e| e.to_string())?;
        }
        Ok(z.finish().map_err(|e| e.to_string())?.into_inner())
    }
}

#[derive(Deserialize, Clone)]
struct Pin {
    sha256: String,
    size: usize,
}

#[derive(Deserialize, Clone)]
struct Pins {
    #[serde(rename = ".CDD")]
    cdd: Pin,
    #[serde(rename = ".CDI")]
    cdi: Pin,
    #[serde(rename = ".spi")]
    spi: Pin,
}

#[derive(Deserialize, Clone)]
struct Hook {
    offset: usize,
    original: String,
    hex: String,
}

#[derive(Deserialize, Clone)]
struct Append {
    offset: usize,
    hex: String,
}

/// A front-panel patch: new code to add after Retevis's, and the few places that jump into it.
#[derive(Deserialize, Clone)]
pub struct Patch {
    format: u32,
    name: String,
    version: String,
    stock: Pins,
    result: Pins,
    hooks: Vec<Hook>,
    append: Append,
}

fn unhex(s: &str) -> Result<Vec<u8>, String> {
    let b = s.as_bytes();
    if !b.len().is_multiple_of(2) {
        return Err("The patch has a broken hex value.".into());
    }
    b.chunks(2)
        .map(|c| {
            let hi = (c[0] as char).to_digit(16);
            let lo = (c[1] as char).to_digit(16);
            hi.zip(lo).map(|(h, l)| (h * 16 + l) as u8).ok_or_else(|| "The patch has a broken hex value.".to_string())
        })
        .collect()
}

impl Patch {
    /// RT95-Open as it comes, with the usual look. The others are in [`crate::look::Look::patch`].
    pub fn built_in() -> Patch {
        crate::look::Look::default().patch().expect("the built-in patch is valid")
    }

    pub fn parse(data: &[u8]) -> Result<Patch, String> {
        let p: Patch = serde_json::from_slice(data).map_err(|_| "This is not an RT95 patch file (.patch.json).".to_string())?;
        if p.format != 1 || p.name != "retevis-rt95-firmware" {
            return Err("This patch is not for the RT95's front panel.".into());
        }
        Ok(p)
    }

    pub fn from_path(path: &Path) -> Result<Patch, String> {
        let len = std::fs::metadata(path).map_err(|e| format!("The file can't be opened: {e}"))?.len();
        if len > 4_000_000 {
            return Err("This file is too big to be an RT95 patch.".into());
        }
        Patch::parse(&std::fs::read(path).map_err(|e| format!("The file can't be read: {e}"))?)
    }

    /// "rt95-open-0.6.0" reads as "RT95-Open 0.6.0"; other names are shown as they are, cut to a sane length.
    pub fn label(&self) -> String {
        match self.version.strip_prefix("rt95-open-") {
            Some(v) => format!("RT95-Open {v}"),
            None => self.version.chars().filter(|c| !c.is_control()).take(40).collect(),
        }
    }
}

/// A complete front-panel image that passed every check. This is the only thing the flasher accepts.
#[derive(Clone)]
pub struct Image {
    label: String,
    stock: bool,
    data: Vec<u8>,
    sha256: String,
}

impl Image {
    pub fn stock(s: &Stock) -> Result<Image, String> {
        Image::check(Stock::LABEL.into(), true, s.0.clone())
    }

    pub fn patched(s: &Stock, p: &Patch) -> Result<Image, String> {
        for (have, want) in [(&s.0.cdd, &p.stock.cdd), (&s.0.cdi, &p.stock.cdi), (&s.0.spi, &p.stock.spi)] {
            if have.len() != want.size || sha256_hex(have) != want.sha256 {
                return Err("This patch was made for a different stock firmware.".into());
            }
        }
        let mut f = s.0.clone();
        let mut replaced = 0;
        for h in &p.hooks {
            let (old, new) = (unhex(&h.original)?, unhex(&h.hex)?);
            let end = h.offset.checked_add(old.len()).filter(|e| *e <= s.0.cdd.len()).ok_or("The patch points outside the firmware.")?;
            replaced += old.len();
            if old.len() != new.len() || old.is_empty() || old.len() > 32 || replaced > 256 {
                return Err("The patch replaces more of the firmware than is allowed.".into());
            }
            if let Some((_, _, what)) = PROTECTED.iter().find(|(a, b, _)| h.offset < *b && end > *a) {
                return Err(format!("The patch would change {what}, which must stay as it is."));
            }
            // Compared with the stock file, not the copy, so two hooks can't quietly overlap.
            if s.0.cdd[h.offset..end] != old[..] || f.cdd[h.offset..end] != old[..] {
                return Err("The patch does not fit this firmware.".into());
            }
            f.cdd[h.offset..end].copy_from_slice(&new);
        }
        let add = unhex(&p.append.hex)?;
        if p.append.offset != f.cdd.len() || f.cdd.len() + add.len() > MAX_IMAGE {
            return Err("The patch does not fit in the radio.".into());
        }
        f.cdd.extend_from_slice(&add);
        let len = (f.cdd.len() as u32).to_le_bytes();
        f.cdi[CDI_LEN..CDI_LEN + 4].copy_from_slice(&len);
        f.spi[SPI_LEN..SPI_LEN + 4].copy_from_slice(&len);
        for (have, want) in [(&f.cdd, &p.result.cdd), (&f.cdi, &p.result.cdi), (&f.spi, &p.result.spi)] {
            if have.len() != want.size || sha256_hex(have) != want.sha256 {
                return Err("The finished firmware does not match the patch's fingerprint, so it can't be used.".into());
            }
        }
        Image::check(p.label(), false, f)
    }

    /// The checks every image passes, stock included, whatever it was made from.
    fn check(label: String, stock: bool, f: Files) -> Result<Image, String> {
        let bad = |why: &str| Err(format!("The firmware failed a safety check: {why}."));
        if f.spi.len() != 10 || f.spi[..2] != [1, 0] || f.spi[6..] != [0; 4] || f.cdi.len() != 278 {
            return bad("it is not an RT95 package");
        }
        let (dest, len, offset) = (u32_at(&f.cdi, 0x100), u32_at(&f.cdi, CDI_LEN) as usize, u32_at(&f.cdi, 0x108) as usize);
        if dest != BASE {
            return bad("it loads at the wrong address");
        }
        if u32_at(&f.spi, SPI_LEN) as usize != len || offset.checked_add(len).is_none_or(|e| e > f.cdd.len()) {
            return bad("its lengths don't agree");
        }
        let data = f.cdd[offset..offset + len].to_vec();
        if data.len() < MODEL_OFFSET + MODEL.len() || data.len().next_multiple_of(BLOCK) > MAX_IMAGE {
            return bad("it has the wrong size");
        }
        let (sp, reset) = (u32_at(&data, 0), u32_at(&data, 4));
        // The main board's image starts with 0x200013E8, so this line also refuses that one.
        if !(sp > 0x2000_2000 && sp <= 0x2000_5000) {
            return bad("it is not for the front panel");
        }
        if reset & 1 == 0 || reset < BASE || reset as usize >= BASE as usize + data.len() {
            return bad("its start address is wrong");
        }
        if &data[MODEL_OFFSET..MODEL_OFFSET + MODEL.len()] != MODEL {
            return bad("it is not for the RT95-P");
        }
        let sha256 = sha256_hex(&data);
        Ok(Image { label, stock, data, sha256 })
    }

    pub fn label(&self) -> &str {
        &self.label
    }
    pub fn is_stock(&self) -> bool {
        self.stock
    }
    pub fn data(&self) -> &[u8] {
        &self.data
    }
    pub fn sha256(&self) -> &str {
        &self.sha256
    }
    pub fn block_count(&self) -> usize {
        self.data.len().div_ceil(BLOCK)
    }

    /// Address and 1,024 bytes of each block, in order; the last one is filled up with zeros.
    pub fn blocks(&self) -> impl Iterator<Item = (u32, [u8; BLOCK])> + '_ {
        self.data.chunks(BLOCK).enumerate().map(|(i, c)| {
            let mut b = [0u8; BLOCK];
            b[..c.len()].copy_from_slice(c);
            (BASE + (i * BLOCK) as u32, b)
        })
    }
}
