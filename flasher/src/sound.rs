//! The radio's own sounds, played on the computer so they can be heard before they are chosen.
//!
//! The radio's RF board makes every sound from a list of notes and pauses; assets/melodies.json has those that are used here. The front panel only
//! sends the number of a sound. This does the same as both: `player` is the RF board, `transfer` is the part of rt95-open's
//! fw/sound.c that picks the numbers while a computer reads or writes the radio.

use std::collections::HashMap;
use std::sync::OnceLock;

pub const RATE: u32 = 44_100;

/// Sound numbers and the time each is asked for, in seconds.
type Asked = Vec<(f64, u8)>;

/// The RF board's table: number -> notes and their lengths in 10 ms. Note N is 76800 / N Hz.
fn melodies() -> &'static HashMap<u8, Vec<(u16, u32)>> {
    static ALL: OnceLock<HashMap<u8, Vec<(u16, u32)>>> = OnceLock::new();
    ALL.get_or_init(|| serde_json::from_str(include_str!("../assets/melodies.json")).expect("the table of sounds is valid"))
}

const PAUSE: u16 = 0;
const AGAIN: u16 = 253;
const SPEAKER_OFF: u16 = 254;
const END: u16 = 255;

/// A sound that goes on for ever (the siren) is cut here.
const LONGEST: f64 = 10.0;

/// Which note sounds from when to when, and when the last sound has ended. A new sound replaces the one that plays at once, and as the
/// speaker is on already it leaves out its first pause.
fn player(asked: &Asked) -> (Vec<(f64, f64, u16)>, f64) {
    let (mut notes, mut on, mut t) = (vec![], false, 0.0);
    for (i, &(start, number)) in asked.iter().enumerate() {
        let Some(melody) = melodies().get(&number) else { continue };
        let stop = asked.get(i + 1).map_or(start + LONGEST, |n| n.0);
        let mut at = usize::from(on);
        t = start;
        // Also when the next one comes at the very same moment, so that it finds the speaker on.
        on = true;
        while t < stop {
            let Some(&(note, length)) = melody.get(at) else { break };
            match note {
                END => break,
                AGAIN => {
                    at = 1;
                    continue;
                }
                _ => {}
            }
            let end = t + length as f64 * 0.01;
            on = note != SPEAKER_OFF;
            if on && note != PAUSE {
                notes.push((t, end.min(stop), note));
            }
            t = end;
            at += 1;
        }
    }
    (notes, t)
}

/// A square wave as it comes out of a small speaker: the overtones up to 9 kHz, weaker from 3.5 kHz on, with soft edges.
fn play_notes(notes: &[(f64, f64, u16)], seconds: f64) -> Vec<i16> {
    let rate = RATE as f64;
    let mut out = vec![0i16; (seconds * rate).round() as usize];
    let mut waves: HashMap<u16, Vec<f32>> = HashMap::new();
    for &(from, to, note) in notes {
        let (a, b) = ((from * rate) as usize, ((to * rate) as usize).min(out.len()));
        let n = b.saturating_sub(a);
        let wave = waves.entry(note).or_default();
        let hz = 76_800.0 / note as f64;
        for i in wave.len()..n {
            let x = std::f64::consts::TAU * hz * i as f64 / rate;
            let w: f64 = (1..18).step_by(2).map(f64::from).filter(|h| hz * h < 9000.0).map(|h| (x * h).sin() / h / (1.0 + (hz * h / 3500.0).powi(2)).sqrt()).sum();
            wave.push((w * 0.28 * 32_000.0) as f32);
        }
        let ramp = ((0.0012 * rate) as usize).min(n / 2);
        for i in 0..n {
            let edge = i.min(n - 1 - i);
            let soft = if edge < ramp { edge as f32 / (ramp - 1).max(1) as f32 } else { 1.0 };
            out[a + i] = (wave[i] * soft) as i16;
        }
    }
    out
}

/// Mono samples at 44,100 a second for the start-up scene with this tune (silence until the tune comes). In step with `look::scene_clip`.
/// Empty when there is nothing to hear.
pub fn start_up(scene: u8, tune: u8) -> Vec<i16> {
    let mut asked: Asked = crate::look::scene_sounds(scene, tune).into_iter().map(|(ms, n)| (ms as f64 / 1000.0, n)).collect();
    if asked.is_empty() && tune == 4 {
        // The radio's own chime needs no scene: it is what the radio does when it starts.
        asked.push((0.0, 3));
    }
    asked.sort_by(|a, b| a.0.total_cmp(&b.0));
    let (notes, end) = player(&asked);
    if notes.is_empty() { vec![] } else { play_notes(&notes, end) }
}

/// The seconds that a transfer takes here, the same as `look::pc_clip`. A real one takes half a minute or more.
const TRANSFER: f64 = 5.0;
/// Seconds for a piece of 16 bytes to go over the cable and into or out of the memory.
const READ_BLOCK: f64 = 0.035;
const WRITE_BLOCK: f64 = 0.055;

/// Sounds 480, 800, 853, 960 and 1280 Hz, and the one that is silent long enough to end a note.
const NOTE: [u8; 6] = [2, 12, 1, 7, 5, 13];
const REST: usize = 5;

/// Which of NOTE belongs to block `n` of `of`. The rules are those of `block` in fw/sound.c, but there are fewer blocks here, so the
/// scale and the end look at how far it is and not at the number.
fn block_sound(kind: u8, write: bool, n: usize, of: usize) -> Option<usize> {
    let p = n % match (kind == 3, write) {
        (true, true) => 16,
        (true, false) => 24,
        (false, true) => 4,
        (false, false) => 6,
    };
    if n + 3 >= of {
        return Some(2);
    }
    match kind {
        0 if n % 2 == 1 => Some(REST),
        0 => {
            let v = made_up_memory(n).iter().fold(n as u32 * 37 + 11, |v, b| (v * 31 + *b as u32) & 0xFFFF) >> 5;
            Some(match (v & 3, v >> 2 & 3) {
                (0, _) => REST,
                (_, 0) => 0,
                (_, k) => k as usize + 1,
            })
        }
        1 | 2 if p == 0 => {
            let k = if kind == 1 { 4 } else { n * 5 / of };
            Some(if write { 4 - k } else { k })
        }
        1 | 2 => (p % 2 == 1).then_some(REST),
        3 => (if write { [2, 0, 2, 0, 0] } else { [2, 4, 2, 3, 0] }).get(p).copied(),
        _ => None,
    }
}

/// 16 bytes that look like a radio's memory: channels of 32 bytes, with a stretch of empty ones now and then. Invented, nobody's data.
fn made_up_memory(n: usize) -> [u8; 16] {
    let channel = n / 2;
    if channel % 16 > 10 {
        return [0xFF; 16];
    }
    let mut x = channel as u32 * 7919 + 13;
    let mut digits = || {
        x = x.wrapping_mul(1_103_515_245).wrapping_add(12_345) & 0x7FFF_FFFF;
        let d = x >> 16;
        ((d % 10) << 4 | (d / 10 % 10)) as u8
    };
    if n.is_multiple_of(2) {
        let (band, shift) = if channel.is_multiple_of(3) { (0x44, 0x50) } else { (0x14, 0x06) };
        let tone = digits() & 0x1F;
        [band, digits(), digits() & 0xF0, 0, 0, shift, 0, 0, 0, 9, 0, 5, tone, tone, 0, 0]
    } else {
        let mut b = *b"\0\0\0\0\0\0\0\0\0CH 00\0\0";
        b[12] += channel as u8 / 10;
        b[13] += channel as u8 % 10;
        b
    }
}

/// A few seconds of a transfer. `kind`: 0 SCI-FI, 1 BLIPS, 2 SCALE, 3 PACKETS, 4 OFF. In step with `look::pc_clip`.
/// Empty when there is nothing to hear.
pub fn transfer(kind: u8, write: bool) -> Vec<i16> {
    if kind > 3 {
        return vec![];
    }
    let step = if write { WRITE_BLOCK } else { READ_BLOCK };
    // The last sound is let to end by itself, within the 5 seconds.
    let of = ((TRANSFER - 0.15) / step) as usize;
    let asked = (0..of).filter_map(|n| Some((n as f64 * step, NOTE[block_sound(kind, write, n, of)?]))).collect();
    play_notes(&player(&asked).0, TRANSFER)
}

/// The samples as a sound file.
pub fn wav(samples: &[i16]) -> Vec<u8> {
    let bytes = samples.len() as u32 * 2;
    let mut w = Vec::with_capacity(44 + bytes as usize);
    w.extend(b"RIFF");
    w.extend((36 + bytes).to_le_bytes());
    w.extend(b"WAVEfmt ");
    w.extend(16u32.to_le_bytes());
    // PCM, one channel, the rate, bytes a second, bytes a sample, bits
    w.extend([1u16, 1].iter().flat_map(|x| x.to_le_bytes()));
    w.extend([RATE, RATE * 2].iter().flat_map(|x| x.to_le_bytes()));
    w.extend([2u16, 16].iter().flat_map(|x| x.to_le_bytes()));
    w.extend(b"data");
    w.extend(bytes.to_le_bytes());
    w.extend(samples.iter().flat_map(|s| s.to_le_bytes()));
    w
}

/// Plays at once and returns at once; whatever was playing stops. Does nothing where there is no sound (and on Linux).
pub fn play(samples: Vec<i16>) {
    stop();
    if !samples.is_empty() {
        speaker::start(wav(&samples));
    }
}

pub fn stop() {
    speaker::stop();
}

#[cfg(windows)]
mod speaker {
    use std::ptr::{null, null_mut};
    use std::sync::{Mutex, PoisonError};

    use windows_sys::Win32::Media::Audio::{PlaySoundW, SND_ASYNC, SND_MEMORY, SND_NODEFAULT};

    /// Windows reads the sound from here for as long as it plays, so it stays until that has been stopped.
    static PLAYING: Mutex<Vec<u8>> = Mutex::new(Vec::new());

    pub fn start(wav: Vec<u8>) {
        let mut p = PLAYING.lock().unwrap_or_else(PoisonError::into_inner);
        // SAFETY: the first call ends the use of the old sound before it is dropped. The new one is a complete WAV in memory that only
        // these two functions replace, under the lock and after stopping it.
        unsafe {
            PlaySoundW(null(), null_mut(), 0);
            *p = wav;
            PlaySoundW(p.as_ptr().cast(), null_mut(), SND_MEMORY | SND_ASYNC | SND_NODEFAULT);
        }
    }

    pub fn stop() {
        let mut p = PLAYING.lock().unwrap_or_else(PoisonError::into_inner);
        // SAFETY: no pointer is passed; afterwards nothing uses the old sound any more.
        unsafe { PlaySoundW(null(), null_mut(), 0) };
        *p = Vec::new();
    }
}

#[cfg(not(windows))]
mod speaker {
    pub fn start(_wav: Vec<u8>) {}
    pub fn stop() {}
}
