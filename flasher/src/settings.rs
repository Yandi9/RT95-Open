//! The sound settings in the radio's own memory, read and saved over the cable with the radio on normally.
//!
//! They are two bytes of the 16 at 0x3200. The rest of those 16 goes back exactly as it was read, and nothing else in
//! the radio's memory can be reached from here: see `allowed` in link.rs.
//!
//! * Byte 0, bits 0-2: the volume. Stock's own BEEP setting.
//! * Byte 3: colour + 10 x transfer sound + 50 with the start-up sound off + 100 with the key beeps off. RT95-Open's; stock doesn't use it.

use crate::link::{Fault, SETTINGS_LEN, Times, Wire, visit_settings};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Sounds {
    /// Start-up sound on
    pub boot: bool,
    /// 0 SCI-FI, 1 BLIPS, 2 SCALE, 3 PACKETS, 4 OFF
    pub transfer: u8,
    /// Key beeps on
    pub keys: bool,
    /// 0..=5, the volume of every one of these sounds. 0 is silent
    pub volume: u8,
}

pub const TRANSFERS: [&str; 5] = ["SCI-FI", "BLIPS", "SCALE", "PACKETS", "Off"];

const VOLUME: usize = 0;
const SUM: usize = 3;

type Block = [u8; SETTINGS_LEN];

impl Sounds {
    fn of(b: &Block) -> Sounds {
        // 200 and more is never written; the firmware reads it as the same less 200.
        let v = b[SUM] % 200;
        Sounds { boot: v / 50 % 2 != 1, transfer: v / 10 % 5, keys: v / 100 == 0, volume: (b[VOLUME] & 7).min(5) }
    }

    fn valid(self) -> bool {
        self.transfer < 5 && self.volume < 6
    }

    /// The block with these settings in it. The very same block when it has them already.
    fn put(self, b: &Block) -> Block {
        let mut new = *b;
        if Sounds::of(b) != self || b[VOLUME] & 7 != self.volume {
            new[VOLUME] = b[VOLUME] & !7 | self.volume;
            new[SUM] = b[SUM] % 10 + 10 * self.transfer + if self.boot { 0 } else { 50 } + if self.keys { 0 } else { 100 };
        }
        new
    }
}

/// Checks the model like `link::check_radio`, and reads the sound settings in the same visit.
pub fn read(wire: &mut dyn Wire, t: Times) -> Result<(String, Sounds), Fault> {
    visit_settings(wire, t, |block| Ok(Sounds::of(&block.read()?)))
}

/// Checks the model, saves the settings, reads them back and compares. Touches nothing else in the radio's memory.
/// Nothing is written when the radio has these settings already.
pub fn save(wire: &mut dyn Wire, t: Times, s: Sounds) -> Result<String, Fault> {
    if !s.valid() {
        return Err(Fault::Strange("the app tried to save a setting that does not exist".into()));
    }
    let (model, ()) = visit_settings(wire, t, |block| {
        let old = block.read()?;
        let new = s.put(&old);
        if new == old {
            return Ok(());
        }
        for _ in 0..2 {
            block.write(&new)?;
            if block.read()? == new {
                return Ok(());
            }
        }
        Err(Fault::Strange("it did not keep the new settings".into()))
    })?;
    Ok(model)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn every() -> impl Iterator<Item = Sounds> {
        (0..120u8).map(|i| Sounds { boot: i % 2 == 0, keys: i / 2 % 2 == 0, transfer: i / 4 % 5, volume: i / 20 })
    }

    #[test]
    fn every_choice_fits_every_byte_and_leaves_the_rest() {
        for v0 in 0..=255u8 {
            for v3 in 0..=255u8 {
                let mut b: Block = std::array::from_fn(|i| (i * 37 + 11) as u8);
                (b[0], b[3]) = (v0, v3);
                for s in every() {
                    let n = s.put(&b);
                    assert_eq!(Sounds::of(&n), s);
                    assert_eq!((n[0] & !7, n[3] % 10), (v0 & !7, v3 % 10), "kept: the other bits and the colour");
                    assert_eq!((&n[1..3], &n[4..]), (&b[1..3], &b[4..]));
                    assert!(n == b || n[3] < 200);
                    assert!(n[0] & 7 == s.volume);
                    assert_eq!(s.put(&n), n, "the second time nothing changes");
                }
            }
        }
    }

    #[test]
    fn the_sums_from_the_firmware_s_documentation() {
        let of = |v| Sounds::of(&[3, 0, 0, v, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
        let on = Sounds { boot: true, transfer: 0, keys: true, volume: 3 };
        assert_eq!(of(0), on);
        assert_eq!(of(7), on);
        assert_eq!(of(134), Sounds { transfer: 3, keys: false, ..on });
        assert_eq!(of(255), of(55));
        assert_eq!(of(255), Sounds { boot: false, ..on });
        assert_eq!(of(199), Sounds { boot: false, keys: false, transfer: 4, volume: 3 });
    }
}
