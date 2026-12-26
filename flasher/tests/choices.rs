//! Everything that is packed into the app: every firmware combination, the pictures and the sounds.

use std::time::Instant;

use rt95flash::firmware::{Image, Patch, Stock};
use rt95flash::look::{self, Clip, H, Look, W};
use rt95flash::sound::{self, RATE};

fn stock() -> Stock {
    let p = std::env::var("RT95_STOCK").expect("set RT95_STOCK to the stock zip");
    Stock::from_path(p.as_ref()).unwrap()
}

fn every_look() -> impl Iterator<Item = Look> {
    (0..=u8::MAX).flat_map(|scene| (0..10).flat_map(move |pc| (0..8).map(move |tune| Look { scene, pc, tune })))
}

#[test]
fn every_combination_makes_a_firmware_that_passes_all_checks() {
    let s = stock();
    let builds = std::env::var_os("RT95_BUILDS").map(std::path::PathBuf::from);
    let mut seen = std::collections::HashMap::new();
    for l in every_look() {
        let p = l.patch();
        assert_eq!(p.is_some(), l.allowed(), "{l:?}");
        let Some(p) = p else { continue };
        let i = Image::patched(&s, &p).unwrap_or_else(|e| panic!("{l:?}: {e}"));
        assert!(!i.is_stock() && i.label().starts_with("RT95-Open "), "{}", i.label());
        assert_eq!(i.label(), Patch::built_in().label());
        // With the folder that was packed at hand: it is this one, and not another of the 270.
        if let Some(b) = &builds {
            let j = Patch::from_path(&b.join(format!("{}_{}_{}", l.scene, l.pc, l.tune)).join("patch.json")).unwrap();
            assert_eq!(i.sha256(), Image::patched(&s, &j).unwrap().sha256(), "{l:?}");
        }
        if let Some(other) = seen.insert(i.sha256().to_string(), l) {
            panic!("{l:?} and {other:?} are the same firmware");
        }
    }
    assert_eq!(seen.len(), 270);
    let usual = Image::patched(&s, &Patch::built_in()).unwrap();
    assert_eq!(seen[usual.sha256()], Look { scene: 0, pc: 2, tune: 0 });
}

#[test]
fn choosing_is_quick() {
    let t = Instant::now();
    assert!(Look { scene: 9, pc: 6, tune: 4 }.patch().is_some());
    let first = t.elapsed();
    let t = Instant::now();
    assert!(Look { scene: 3, pc: 1, tune: 2 }.patch().is_some());
    println!("the first patch {first:?}, the next {:?}", t.elapsed());
    assert!(first.as_millis() < 1500);
}

/// The recordings that were packed, when their folder is given: RT95_PREVIEWS.
fn recorded(name: &str) -> Option<Vec<u8>> {
    let dir = std::path::PathBuf::from(std::env::var_os("RT95_PREVIEWS")?);
    Some(std::fs::read(dir.join(format!("{name}.raw"))).unwrap())
}

#[test]
fn every_picture_comes_out_as_it_was_recorded() {
    let mut all: Vec<(String, Clip)> = (0..10).map(|s| (format!("scene_{s}"), look::scene_clip(s))).collect();
    for pc in 1..=6 {
        for (write, name) in [(false, "read"), (true, "write")] {
            all.push((format!("pc_{pc}_{name}"), look::pc_clip(pc, write)));
        }
    }
    for (name, c) in &all {
        let n = c.frames.len();
        assert!(if name.starts_with("pc") { n == 125 } else { (25..=300).contains(&n) }, "{name}: {n} pictures");
        assert!(c.frames.iter().all(|f| f.len() == W * H));
        assert!(c.frames.windows(2).any(|w| w[0] != w[1]), "{name} stands still");
        if let Some(raw) = recorded(name) {
            let bytes: Vec<u8> = c.frames.iter().flatten().flat_map(|p| p.to_le_bytes()).collect();
            assert!(bytes == raw, "{name}");
        }
    }
    for (i, (name, a)) in all.iter().enumerate() {
        assert!(all[..i].iter().all(|(_, b)| a.frames != b.frames), "{name} is there twice");
    }
    // What isn't there is a dark screen, not a crash.
    for c in [look::scene_clip(10), look::scene_clip(255), look::pc_clip(0, false), look::pc_clip(7, true)] {
        assert_eq!(c.frames, vec![vec![0; W * H]]);
    }
    let t = Instant::now();
    look::pc_clip(2, true);
    println!("a recording of 125 pictures: {:?}", t.elapsed());
}

/// Hz, from the times the wave crosses zero going up.
fn pitch(s: &[i16]) -> f64 {
    let ups: Vec<usize> = (1..s.len()).filter(|i| s[i - 1] <= 0 && s[*i] > 0).collect();
    if ups.len() < 2 { 0.0 } else { (ups.len() - 1) as f64 * RATE as f64 / (ups[ups.len() - 1] - ups[0]) as f64 }
}

/// The parts that can be heard: from, to (seconds) and how high.
fn heard(s: &[i16]) -> Vec<(f64, f64, f64)> {
    let gap = RATE as usize / 250;
    let (mut parts, mut start, mut last) = (vec![], None, 0);
    for i in 0..=s.len() {
        let loud = s.get(i).is_some_and(|x| x.abs() > 900);
        if loud {
            start.get_or_insert(i);
            last = i;
        } else if let Some(a) = start.filter(|_| i == s.len() || i - last > gap) {
            parts.push((a as f64 / RATE as f64, last as f64 / RATE as f64, pitch(&s[a..last])));
            start = None;
        }
    }
    parts
}

#[test]
fn the_radio_s_chime_and_the_silence() {
    // Sound 3: a pause of 0.1 s, then 1097, 1280, 1536 and 1920 Hz without a gap, 0.42 s in all, then the speaker goes off.
    let s = sound::start_up(0, 4);
    let h = heard(&s);
    assert_eq!(h.len(), 1, "{h:?}");
    assert!((h[0].0 - 0.1).abs() < 0.02 && (h[0].1 - 0.52).abs() < 0.02, "{h:?}");
    assert!((s.len() as f64 / RATE as f64 - 0.62).abs() < 0.02);
    assert!(sound::start_up(200, 0).is_empty() && sound::start_up(0, 77).is_empty());
    for w in [true, false] {
        assert!(sound::transfer(4, w).is_empty() && sound::transfer(99, w).is_empty());
    }
}

#[test]
fn every_allowed_pair_has_its_start_up_sound() {
    for l in every_look().filter(|l| l.allowed() && l.pc == 1) {
        let s = sound::start_up(l.scene, l.tune);
        let h = heard(&s);
        assert!(!h.is_empty(), "{l:?} is silent");
        let (pictures, seconds) = (look::scene_clip(l.scene).frames.len() as f64 / 25.0, s.len() as f64 / RATE as f64);
        assert!(h[0].0 < pictures + 0.1 && seconds < pictures + 2.0, "{l:?}: first heard at {:.2} s, {seconds:.2} s long, scene {pictures} s", h[0].0);
        assert!(h[h.len() - 1].1 < seconds, "{l:?} is cut off");
        assert!(s.iter().all(|x| x.abs() < 16_000), "{l:?} is too loud");
    }
}

#[test]
fn transfers_last_as_long_as_their_pictures() {
    let mut all = vec![];
    for kind in 0..4 {
        for write in [false, true] {
            let t = Instant::now();
            let s = sound::transfer(kind, write);
            println!("transfer {kind} {write}: {:?}", t.elapsed());
            assert_eq!(s.len(), 125 * RATE as usize / 25);
            let h = heard(&s);
            // It is heard all the way through, and ends with sound 1, which is 853 Hz.
            assert!(h.len() > 5 && h[0].0 < 0.5 && h[h.len() - 1].1 > 4.6 && h[h.len() - 1].1 < 4.99, "{kind} {write}: {h:?}");
            let end = (h[h.len() - 1].1 * RATE as f64) as usize;
            assert!((pitch(&s[end - RATE as usize / 12..end]) - 853.3).abs() < 15.0, "{kind} {write}");
            assert!(h.iter().all(|p| p.2 > 440.0 && p.2 < 1400.0), "{kind} {write}: {h:?}");
            if kind == 2 {
                // The scale goes one way only.
                let up: Vec<f64> = h[1..h.len() - 1].iter().map(|p| if write { -p.2 } else { p.2 }).collect();
                assert!(up.windows(2).all(|w| w[0] <= w[1] + 25.0), "{h:?}");
            }
            all.push(s);
        }
    }
    all.dedup();
    assert_eq!(all.len(), 8);
}

#[test]
fn a_sound_file_that_windows_can_play() {
    let w = sound::wav(&[1, -2, 3]);
    assert_eq!(w.len(), 50);
    assert_eq!(&w[..4], b"RIFF");
    assert_eq!(u32::from_le_bytes(w[4..8].try_into().unwrap()) as usize, w.len() - 8);
    assert_eq!(&w[8..24], b"WAVEfmt \x10\0\0\0\x01\0\x01\0");
    assert_eq!(&w[24..36], [0x44, 0xAC, 0, 0, 0x88, 0x58, 1, 0, 2, 0, 16, 0]);
    assert_eq!(&w[36..], b"data\x06\0\0\0\x01\0\xFE\xFF\x03\0");
    // On this computer these do nothing, but they must not fail.
    sound::play(vec![0; 100]);
    sound::play(vec![]);
    sound::stop();
}

/// To listen to them: saves every sound in the folder RT95_SOUNDS.
#[test]
#[ignore = "only saves files"]
fn save_the_sounds_to_listen_to() {
    let dir = std::path::PathBuf::from(std::env::var_os("RT95_SOUNDS").expect("set RT95_SOUNDS to a folder"));
    for kind in 0..4 {
        for (write, name) in [(false, "read"), (true, "write")] {
            std::fs::write(dir.join(format!("transfer_{kind}_{name}.wav")), sound::wav(&sound::transfer(kind, write))).unwrap();
        }
    }
    for l in every_look().filter(|l| l.allowed() && l.pc == 1) {
        std::fs::write(dir.join(format!("start_{}_{}.wav", l.scene, l.tune)), sound::wav(&sound::start_up(l.scene, l.tune))).unwrap();
    }
}
