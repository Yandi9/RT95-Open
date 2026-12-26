//! What the user can choose: the start-up scene, the picture for a computer, and the sounds.
//!
//! Both files read here are made by the scripts in tools/, which also describe their format:
//! assets/variants.bin has the patch for every combination, assets/previews.bin has the pictures and the times of the sounds.

use std::collections::HashMap;
use std::io::Read;
use std::sync::OnceLock;

use serde::Deserialize;
use serde_json::{Value, json};

use crate::firmware::Patch;

/// Built into the firmware, so changing one means flashing. Numbers as in rt95-open/tools/build.py.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct Look {
    /// 0..=9, index into SCENES
    pub scene: u8,
    /// 1..=6; PCVIEWS[pc - 1]
    pub pc: u8,
    /// 0..=4, index into TUNES
    pub tune: u8,
}

impl Default for Look {
    fn default() -> Self {
        Look { scene: 0, pc: 2, tune: 0 }
    }
}

/// Name and one short line about it.
pub const SCENES: [(&str, &str); 10] = [
    ("Morse, waves and satellite", "Your callsign is keyed in Morse, waves rise, a satellite passes."),
    ("Fade", "Your callsign comes up from black."),
    ("Spectrum", "Bars rise and fall like a spectrum."),
    ("Scope", "A sine wave dies away into a line."),
    ("Sweep line", "A line of light leaves the letters behind."),
    ("Counter", "Digits roll and lock into your callsign."),
    ("Dial", "The scale of an old receiver runs in."),
    ("Waves", "Rings leave an antenna."),
    ("Morse", "Each letter is keyed, then lights up."),
    ("Satellite", "A satellite passes and lights the letters."),
];
pub const PCVIEWS: [(&str, &str); 6] = [
    ("Cable", "Packets run between the radio and the computer."),
    ("Waves", "Waves leave the antenna, or come in."),
    ("Memory map", "A cell lights for each piece of the memory."),
    ("Arrows", "Arrows point the way the data goes."),
    ("Bits", "Ones and zeros rise or fall."),
    ("Callsign", "Your callsign fills up."),
];
pub const TUNES: [&str; 5] = ["Three rising notes", "Two quick beeps", "A burst of six", "A beep for each letter", "The radio's own chime"];

impl Look {
    /// A beep for each letter needs a scene that lights the letters one by one.
    pub fn allowed(self) -> bool {
        self.scene < 10 && (1..=6).contains(&self.pc) && self.tune < 5 && (self.tune != 3 || [0, 4, 5, 8, 9].contains(&self.scene))
    }

    /// The patch for this choice, from assets/variants.bin. None when it isn't allowed.
    ///
    /// What comes out is only a patch: `Image::patched` still decides if the firmware made with it can be used.
    pub fn patch(self) -> Option<Patch> {
        if !self.allowed() {
            return None;
        }
        static ALL: OnceLock<Option<Variants>> = OnceLock::new();
        ALL.get_or_init(|| Variants::open(include_bytes!("../assets/variants.bin"))).as_ref()?.patch(self)
    }
}

/// A .lzma stream, whole. None when it is damaged.
pub(crate) fn unpack(data: &[u8]) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    lzma_rust2::LzmaReader::new_mem_limit(data, 32 * 1024, None).ok()?.read_to_end(&mut out).ok()?;
    Some(out)
}

/// Splits `n` bytes off the front.
fn cut<'a>(b: &mut &'a [u8], n: usize) -> Option<&'a [u8]> {
    let (a, rest) = b.split_at_checked(n)?;
    *b = rest;
    Some(a)
}

/// A length (4 bytes) and as much JSON.
fn header<T: serde::de::DeserializeOwned>(b: &mut &[u8]) -> Option<T> {
    let n = u32::from_le_bytes(cut(b, 4)?.try_into().ok()?);
    serde_json::from_slice(cut(b, n as usize)?).ok()
}

fn hex(b: &[u8]) -> String {
    const D: &[u8; 16] = b"0123456789abcdef";
    b.iter().flat_map(|x| [D[(x >> 4) as usize] as char, D[(x & 15) as usize] as char]).collect()
}

/// Every combination, unpacked: about 5 MB. See tools/pack_variants.py.
struct Variants {
    /// What all patches have in common, as in a patch file.
    common: Value,
    /// Where each one's own bytes are in `data`.
    at: HashMap<Look, std::ops::Range<usize>>,
    data: Vec<u8>,
}

impl Variants {
    fn open(packed: &[u8]) -> Option<Variants> {
        #[derive(Deserialize)]
        struct Head {
            patch: Value,
            variants: Vec<(u8, u8, u8, usize)>,
        }
        let data = unpack(packed)?;
        let mut rest = &data[..];
        let head: Head = header(&mut rest)?;
        let hooks: usize = head.patch["hooks"].as_array()?.iter().map(|h| h["original"].as_str().map_or(0, |s| s.len() / 2)).sum();
        let (mut at, mut pos) = (HashMap::new(), data.len() - rest.len());
        for (scene, pc, tune, code) in head.variants {
            let end = pos.checked_add(3 * 32 + hooks)?.checked_add(code).filter(|e| *e <= data.len())?;
            at.insert(Look { scene, pc, tune }, pos..end);
            pos = end;
        }
        Some(Variants { common: head.patch, at, data })
    }

    /// Puts the patch file together again, and reads it like any other.
    fn patch(&self, look: Look) -> Option<Patch> {
        let mut b = &self.data[self.at.get(&look)?.clone()];
        let sums = cut(&mut b, 3 * 32)?;
        let mut p = self.common.clone();
        for h in p["hooks"].as_array_mut()? {
            let n = h["original"].as_str()?.len() / 2;
            h["hex"] = hex(cut(&mut b, n)?).into();
        }
        p["append"]["hex"] = hex(b).into();
        let size = p["append"]["offset"].as_u64()? + b.len() as u64;
        p["result"] = json!({
            ".CDD": { "sha256": hex(&sums[..32]), "size": size },
            ".CDI": { "sha256": hex(&sums[32..64]), "size": p["stock"][".CDI"]["size"] },
            ".spi": { "sha256": hex(&sums[64..]), "size": p["stock"][".spi"]["size"] },
        });
        Patch::parse(&serde_json::to_vec(&p).ok()?).ok()
    }
}

pub const W: usize = 160;
pub const H: usize = 128;

/// Pictures of the radio's screen, recorded from the real firmware in the emulator. 25 a second.
#[derive(Clone, Default)]
pub struct Clip {
    /// Each W * H pixels, RGB565, row by row. Never empty: at least one picture.
    pub frames: Vec<Vec<u16>>,
}

/// The start-up scene, to its end.
pub fn scene_clip(scene: u8) -> Clip {
    clip(&format!("scene_{scene}"))
}

/// The PC picture while a computer reads (`write` false) or writes the radio, from 0 to 100 %.
pub fn pc_clip(pc: u8, write: bool) -> Clip {
    clip(&format!("pc_{pc}_{}", if write { "write" } else { "read" }))
}

fn clip(name: &str) -> Clip {
    let found = previews().and_then(|p| p.clips.get(name)).and_then(|(packed, n)| pictures(&unpack(packed)?, *n));
    // A dark screen for a recording that isn't there.
    Clip { frames: found.unwrap_or_else(|| vec![vec![0; W * H]]) }
}

/// When the radio is asked for which sound: milliseconds after the scene starts, and the number of the sound. Empty: silence.
pub(crate) fn scene_sounds(scene: u8, tune: u8) -> Vec<(u32, u8)> {
    previews().and_then(|p| p.events.get(&scene)?.get(&tune).cloned()).unwrap_or_default()
}

/// What is in assets/previews.bin: see tools/pack_previews.py.
struct Previews {
    /// Name -> the packed recording, and how many pictures are in it.
    clips: HashMap<String, (&'static [u8], usize)>,
    /// Scene -> tune -> sounds.
    events: HashMap<u8, HashMap<u8, Vec<(u32, u8)>>>,
}

fn previews() -> Option<&'static Previews> {
    static ALL: OnceLock<Option<Previews>> = OnceLock::new();
    ALL.get_or_init(|| Previews::open(include_bytes!("../assets/previews.bin"))).as_ref()
}

impl Previews {
    fn open(mut b: &'static [u8]) -> Option<Previews> {
        #[derive(Deserialize)]
        struct Head {
            clips: Vec<(String, usize, usize)>,
            events: HashMap<u8, HashMap<u8, Vec<(u32, u8)>>>,
        }
        let n = u32::from_le_bytes(cut(&mut b, 4)?.try_into().ok()?);
        let head: Head = serde_json::from_slice(&unpack(cut(&mut b, n as usize)?)?).ok()?;
        let clips = head.clips.into_iter().map(|(name, len, n)| Some((name, (cut(&mut b, len)?, n)))).collect::<Option<_>>()?;
        Some(Previews { clips, events: head.events })
    }
}

/// 7 bits in each byte, the lowest first; bit 7 set when another byte follows.
fn number(b: &mut &[u8]) -> Option<usize> {
    let mut v = 0;
    for shift in [0, 7, 14, 21] {
        let x = cut(b, 1)?[0] as usize;
        v |= (x & 127) << shift;
        if x < 128 {
            return Some(v);
        }
    }
    None
}

/// Draws the `count` pictures of a recording: only what changes from one to the next is in it.
fn pictures(mut b: &[u8], count: usize) -> Option<Vec<Vec<u16>>> {
    let n = u16::from_le_bytes(cut(&mut b, 2)?.try_into().ok()?) as usize;
    let colours: Vec<u16> = cut(&mut b, 2 * n)?.chunks(2).map(|c| u16::from_le_bytes([c[0], c[1]])).collect();
    let (mut screen, mut which) = (vec![*colours.first()?; W * H], vec![0usize; W * H]);
    let (mut at, mut frames) = (0, Vec::with_capacity(count.min(1000)));
    while !b.is_empty() {
        match number(&mut b)? {
            0 => at += number(&mut b)?,
            x => {
                which[at] ^= x;
                screen[at] = *colours.get(which[at])?;
                at += 1;
            }
        }
        while at >= W * H {
            if frames.len() == count {
                return None;
            }
            frames.push(screen.clone());
            at -= W * H;
        }
    }
    (at == 0 && count > 0 && frames.len() == count).then_some(frames)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn damaged_files_are_refused_and_never_crash() {
        let good = include_bytes!("../assets/variants.bin");
        for n in [0, 1, 12, 13, 40, 999, good.len() / 2, good.len() - 9] {
            assert!(Variants::open(&good[..n]).is_none(), "{n}");
        }
        for at in [0, 3, 14, 60, 5000] {
            let mut b = good.to_vec();
            b[at] ^= 0x10;
            if let Some(v) = Variants::open(&b) {
                let _ = v.patch(Look::default());
            }
        }
        for n in 0..200 {
            assert!(Previews::open(&include_bytes!("../assets/previews.bin")[..n]).is_none());
        }
        // One colour, then: too far, not to the end of a picture, an unknown colour, a number that never ends, one picture too many.
        let one = [1, 0, 0x34, 0x12];
        let whole = [0, 0x80, 0xA0, 0x01];
        assert_eq!(pictures(&[&one[..], &whole].concat(), 1), Some(vec![vec![0x1234; W * H]]));
        for (rest, n) in [(&[0, 0xFF, 0xFF, 0xFF, 0x7F][..], 1), (&[0, 5], 1), (&[1], 1), (&[0x80; 9], 1), (&whole, 0), (&whole, 2), (&[], 0), (&[0], 1)] {
            assert!(pictures(&[&one[..], rest].concat(), n).is_none(), "{rest:?}");
        }
        assert!(pictures(&[0, 0], 1).is_none());
    }
}
