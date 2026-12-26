//! Finds Retevis's stock firmware on this computer, and keeps a checked copy so the way back is always there.

use std::path::{Path, PathBuf};

use crate::firmware::Stock;

/// `%LOCALAPPDATA%\RT95-Flasher` on Windows.
pub fn app_folder() -> Option<PathBuf> {
    let base = std::env::var_os("LOCALAPPDATA")
        .or_else(|| std::env::var_os("XDG_DATA_HOME"))
        .map(PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(|h| Path::new(&h).join(".local/share")))?;
    Some(base.join("RT95-Flasher"))
}

fn kept() -> Option<PathBuf> {
    Some(app_folder()?.join("RT95_stock_LCD_V1.41.zip"))
}

/// Saves a checked copy. Failing is harmless: the file is just asked for again next time.
pub fn keep(stock: &Stock) {
    if let (Some(path), Ok(zip)) = (kept(), stock.to_zip())
        && let Some(dir) = path.parent()
        && std::fs::create_dir_all(dir).is_ok()
        && Stock::from_path(&path).is_err()
    {
        let _ = std::fs::write(path, zip);
    }
}

/// Looks in the kept copy, beside the app, then in Downloads, Desktop and Documents (and one folder down).
pub fn find_stock() -> Option<(Stock, PathBuf)> {
    if let Some(p) = kept()
        && let Ok(s) = Stock::from_path(&p)
    {
        return Some((s, p));
    }
    let mut dirs = Vec::new();
    if let Ok(exe) = std::env::current_exe()
        && let Some(d) = exe.parent()
    {
        dirs.push(d.to_path_buf());
    }
    if let Some(home) = std::env::var_os("USERPROFILE").or_else(|| std::env::var_os("HOME")) {
        for d in ["Downloads", "Desktop", "Documents"] {
            dirs.push(Path::new(&home).join(d));
        }
    }
    for d in &dirs {
        if let Some(hit) = look_in(d, true) {
            return Some(hit);
        }
    }
    None
}

/// This folder first, then the folders in it that have the radio's name.
fn look_in(dir: &Path, deeper: bool) -> Option<(Stock, PathBuf)> {
    if let Ok(stock) = Stock::from_folder(dir) {
        return Some((stock, dir.to_path_buf()));
    }
    if !deeper {
        return None;
    }
    let mut folders: Vec<PathBuf> = std::fs::read_dir(dir)
        .ok()?
        .flatten()
        .take(5000)
        .filter(|e| {
            let name = e.file_name().to_string_lossy().to_ascii_lowercase();
            e.file_type().is_ok_and(|t| t.is_dir()) && (name.contains("rt95") || name.contains("rt-95"))
        })
        .map(|e| e.path())
        .collect();
    folders.sort();
    folders.iter().find_map(|d| look_in(d, false))
}
