//! The licences of everything inside the program, collected by tools/pack_notices.py.

use crate::{finder, look};
use std::path::PathBuf;

pub fn text() -> Option<Vec<u8>> {
    look::unpack(include_bytes!("../assets/notices.txt.lzma"))
}

/// Writes them to `LICENCES.txt` next to the kept stock file, and says where that is.
pub fn save() -> Option<PathBuf> {
    let dir = finder::app_folder()?;
    std::fs::create_dir_all(&dir).ok()?;
    let path = dir.join("LICENCES.txt");
    std::fs::write(&path, text()?).ok()?;
    Some(path)
}

#[cfg(test)]
mod tests {
    #[test]
    fn the_licences_are_all_there() {
        let t = String::from_utf8(super::text().unwrap()).unwrap();
        for part in ["Font: Oxanium", "Font: Archivo", "Font: Barlow", "SIL OPEN FONT LICENSE Version 1.1", "Mozilla Public License", "lzma-rust2", "Slint Royalty-free", "MIT License"] {
            assert!(t.contains(part), "{part}");
        }
    }
}
