//! What the user chose for the look and the sounds, remembered in `choices.json` next to the kept stock file.

use rt95flash::finder;
use rt95flash::look::Look;
use rt95flash::settings::{Sounds, TRANSFERS};
use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, PartialEq)]
pub struct Choices {
    pub look: Look,
    pub sounds: Sounds,
    /// Not picked yet: the radio keeps the key beeps and the volume that it has.
    pub keep_keys: bool,
    pub keep_volume: bool,
    /// No sound with the previews in the app.
    pub mute: bool,
    /// The user has looked: the serial number is 2101 or higher. Older radios can be ruined, and nothing on the cable tells for sure.
    pub serial_ok: bool,
}

/// As the file has it. Fields that are missing or make no sense get their first value.
#[derive(Serialize, Deserialize)]
#[serde(default)]
struct Saved {
    start_animation: u8,
    start_tune: u8,
    start_sound: bool,
    computer_animation: u8,
    computer_sound: u8,
    /// null: not picked
    key_beeps: Option<bool>,
    volume: Option<u8>,
    mute_previews: bool,
    serial_2101_or_higher: bool,
}

impl Default for Saved {
    fn default() -> Self {
        Saved::from(Choices::default())
    }
}

impl Default for Choices {
    fn default() -> Self {
        // As the firmware starts out, with the volume in the middle.
        Choices { look: Look::default(), sounds: Sounds { boot: true, transfer: 0, keys: true, volume: 3 }, keep_keys: true, keep_volume: true, mute: false, serial_ok: false }
    }
}

impl From<Choices> for Saved {
    fn from(c: Choices) -> Self {
        Saved {
            start_animation: c.look.scene,
            start_tune: c.look.tune,
            start_sound: c.sounds.boot,
            computer_animation: c.look.pc,
            computer_sound: c.sounds.transfer,
            key_beeps: (!c.keep_keys).then_some(c.sounds.keys),
            volume: (!c.keep_volume).then_some(c.sounds.volume),
            mute_previews: c.mute,
            serial_2101_or_higher: c.serial_ok,
        }
    }
}

impl From<Saved> for Choices {
    fn from(s: Saved) -> Self {
        let first = Choices::default();
        let volume = s.volume.filter(|v| *v <= 5);
        let look = Look { scene: s.start_animation, pc: s.computer_animation, tune: s.start_tune };
        Choices {
            look: if look.allowed() { look } else { first.look },
            sounds: Sounds {
                boot: s.start_sound,
                transfer: if usize::from(s.computer_sound) < TRANSFERS.len() { s.computer_sound } else { first.sounds.transfer },
                keys: s.key_beeps.unwrap_or(first.sounds.keys),
                volume: volume.unwrap_or(first.sounds.volume),
            },
            keep_keys: s.key_beeps.is_none(),
            keep_volume: volume.is_none(),
            mute: s.mute_previews,
            serial_ok: s.serial_2101_or_higher,
        }
    }
}

const FILE: &str = "choices.json";

pub fn load() -> Choices {
    finder::app_folder()
        .and_then(|d| std::fs::read(d.join(FILE)).ok())
        .and_then(|b| serde_json::from_slice::<Saved>(&b).ok())
        .map(Choices::from)
        .unwrap_or_default()
}

/// Failing is harmless: the app then starts with the first choices next time.
pub fn save(c: &Choices) {
    let Some(dir) = finder::app_folder() else { return };
    let _ = std::fs::create_dir_all(&dir);
    if let Ok(text) = serde_json::to_vec_pretty(&Saved::from(*c)) {
        let new = dir.join("choices.new");
        if std::fs::write(&new, text).is_ok() {
            let _ = std::fs::rename(new, dir.join(FILE));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_strange_file_gives_choices_that_are_allowed() {
        for t in ["{}", r#"{"start_animation":99,"volume":77,"computer_sound":9}"#, r#"{"start_animation":1,"start_tune":3}"#, r#"{"computer_animation":0}"#] {
            let c = Choices::from(serde_json::from_str::<Saved>(t).unwrap());
            assert!(c.look.allowed() && c.sounds.volume <= 5 && usize::from(c.sounds.transfer) < TRANSFERS.len(), "{t}");
        }
        let first = Choices::default();
        assert!(first.keep_keys && first.keep_volume && !first.serial_ok, "nothing is changed on the radio that was not picked");
        for c in [first, Choices { serial_ok: true, ..first }, Choices { mute: true, keep_volume: false, ..first }, Choices { keep_keys: false, ..first }] {
            assert!(Choices::from(serde_json::from_slice::<Saved>(&serde_json::to_vec(&Saved::from(c)).unwrap()).unwrap()) == c);
        }
    }
}
