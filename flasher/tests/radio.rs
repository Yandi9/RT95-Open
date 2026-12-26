//! The whole conversation against a pretend radio, including everything that can go wrong on the way.

use std::collections::VecDeque;
use std::io;
use std::time::Duration;

use rt95flash::firmware::{BASE, Image, Patch, Stock};
use rt95flash::link::{Fault, Stopped, Times, Wire, check_radio, flash};
use rt95flash::settings::{self, Sounds};

// Short, but not so short that a busy computer makes the pretend radio late.
const FAST: Times = Times {
    hello: Duration::from_millis(60),
    first_block: Duration::from_millis(60),
    block: Duration::from_millis(60),
    end: Duration::from_millis(60),
    pause: Duration::from_millis(1),
};

fn stock() -> Stock {
    let p = std::env::var("RT95_STOCK").expect("set RT95_STOCK to the stock zip");
    Stock::from_path(p.as_ref()).unwrap()
}

#[derive(Default)]
struct Radio {
    echo: bool,
    update: bool,
    out: VecDeque<u8>,
    sent: Vec<Vec<u8>>,
    flash: Vec<u8>,
    ended: bool,
    /// Block number (from 1) -> how many times to misbehave, and how.
    trouble: Option<(usize, usize, Trouble)>,
    deaf_hellos: usize,
    id: Vec<u8>,
    silent_end: bool,
    dead_after: Option<usize>,
    /// The memory chip, with the settings at 0x3200. Empty: this radio does not answer for it.
    memory: Vec<u8>,
    /// How many times each of these still goes wrong.
    reads: (usize, Memory),
    writes: (usize, Memory),
}

/// What can go wrong with the settings.
#[derive(Clone, Copy, PartialEq, Default, Debug)]
enum Memory {
    #[default]
    Fine,
    /// A read with a wrong checksum.
    BadSum,
    /// A read with a changed byte.
    Changed,
    /// A read of some other place.
    Elsewhere,
    Cut,
    Silence,
    BadEcho,
    Nak,
    /// The radio says it has it, but the memory stays as it was.
    Forgets,
    Unplugged,
}

#[derive(Clone, Copy, PartialEq)]
enum Trouble {
    Nak,
    Silence,
    BadEcho,
    Unplugged,
}

impl Radio {
    fn updating(echo: bool) -> Radio {
        Radio { echo, update: true, flash: vec![0xEE; 0x1E000], ..Default::default() }
    }
    fn normal() -> Radio {
        let memory = (0..0x8000u32).map(|i| (i * i / 7 + i) as u8).collect();
        Radio { echo: true, id: b"IRT95-P\0\x01V100\0\0\x06".to_vec(), memory, ..Default::default() }
    }
    /// As above, with this in bytes 0 and 3 of the settings.
    fn set(volume: u8, sum: u8) -> Radio {
        let mut r = Radio::normal();
        (r.memory[0x3200], r.memory[0x3203]) = (volume, sum);
        r
    }
    /// Reads and writes of the memory that arrived.
    fn asked(&self, letter: u8) -> usize {
        self.sent.iter().filter(|m| m[0] == letter && m.len() == if letter == b'R' { 4 } else { 22 }).count()
    }
}

impl Wire for Radio {
    fn write(&mut self, m: &[u8]) -> io::Result<()> {
        if self.dead_after.is_some_and(|n| self.sent.len() >= n) {
            return Err(io::Error::new(io::ErrorKind::BrokenPipe, "gone"));
        }
        self.sent.push(m.to_vec());
        let mut echo = self.echo.then(|| m.to_vec());
        let mut answer: Vec<u8> = vec![];
        if m == b"PROGRAM" {
            if self.deaf_hellos > 0 {
                self.deaf_hellos -= 1;
                echo = None;
            } else {
                answer = if self.update { vec![6] } else { b"QX\x06".to_vec() };
            }
        } else if m == [2] && !self.update {
            answer = self.id.clone();
        } else if m == b"END" && !self.update {
            answer = vec![6];
        } else if m.len() == 4 && m[0] == b'R' && !self.update {
            let at = u16::from_be_bytes([m[1], m[2]]) as usize;
            let how = if self.reads.0 > 0 { self.reads.1 } else { Memory::Fine };
            self.reads.0 = self.reads.0.saturating_sub(1);
            let from = if how == Memory::Elsewhere { at + 16 } else { at };
            let mut f = vec![b'W', (from >> 8) as u8, from as u8, 16];
            f.extend(&self.memory[from..from + 16]);
            f.push(f[1..].iter().fold(0, |a: u8, b| a.wrapping_add(*b)));
            f.push(6);
            match how {
                Memory::BadSum => f[20] ^= 0x10,
                Memory::Changed => f[9] ^= 0x01,
                Memory::Cut => f.truncate(15),
                Memory::Silence => f.clear(),
                Memory::BadEcho => echo.as_mut().unwrap()[2] ^= 1,
                Memory::Unplugged => return Err(io::Error::new(io::ErrorKind::BrokenPipe, "unplugged")),
                _ => {}
            }
            answer = f;
        } else if m.len() == 22 && m[0] == b'W' && !self.update {
            let at = u16::from_be_bytes([m[1], m[2]]) as usize;
            assert_eq!(m[20], m[1..20].iter().fold(0, |a: u8, b| a.wrapping_add(*b)));
            let how = if self.writes.0 > 0 { self.writes.1 } else { Memory::Fine };
            self.writes.0 = self.writes.0.saturating_sub(1);
            answer = vec![6];
            match how {
                Memory::Fine => self.memory[at..at + 16].copy_from_slice(&m[4..20]),
                Memory::Forgets => {}
                Memory::Nak => answer = vec![0x0A],
                Memory::Silence => answer.clear(),
                Memory::BadEcho => echo.as_mut().unwrap()[9] ^= 1,
                Memory::Unplugged => return Err(io::Error::new(io::ErrorKind::BrokenPipe, "unplugged")),
                other => panic!("{other:?} is not for writing"),
            }
        } else if m == [0x18] && self.update {
            self.ended = true;
            if !self.silent_end {
                answer = vec![6];
            }
        } else if m.len() == 1032 && self.update {
            let addr = u32::from_le_bytes(m[1..5].try_into().unwrap());
            let at = (addr - BASE) as usize;
            let n = at / 1024 + 1;
            let mut ok = true;
            if let Some((block, times, how)) = &mut self.trouble
                && *block == n
                && *times > 0
            {
                *times -= 1;
                ok = false;
                match how {
                    Trouble::Nak => answer = vec![0x15],
                    Trouble::Silence => {}
                    Trouble::BadEcho => echo.as_mut().unwrap()[500] ^= 0x40,
                    Trouble::Unplugged => return Err(io::Error::new(io::ErrorKind::BrokenPipe, "unplugged")),
                }
            }
            if ok {
                self.flash[at..at + 1024].copy_from_slice(&m[5..1029]);
                answer = vec![6];
            }
        }
        self.out.extend(echo.into_iter().flatten());
        self.out.extend(answer);
        Ok(())
    }
    fn read(&mut self, buf: &mut [u8], wait: Duration) -> io::Result<usize> {
        // Hands out a few bytes at a time, as a real port does.
        let n = buf.len().min(self.out.len()).min(61);
        if n == 0 {
            std::thread::sleep(wait);
        }
        for b in &mut buf[..n] {
            *b = self.out.pop_front().unwrap();
        }
        Ok(n)
    }
    fn clear(&mut self) -> io::Result<()> {
        self.out.clear();
        Ok(())
    }
}

/// The patch file that people can download.
const OPEN: &[u8] = include_bytes!("../../download/rt95-open-0.7.0.patch.json");

fn images() -> [Image; 2] {
    let s = stock();
    [Image::stock(&s).unwrap(), Image::patched(&s, &Patch::parse(OPEN).unwrap()).unwrap()]
}

fn run(r: &mut Radio, i: &Image) -> (Result<(), Stopped>, Vec<(usize, usize)>) {
    let mut p = vec![];
    let res = flash(r, i, FAST, &mut |a, b| p.push((a, b)));
    (res, p)
}

#[test]
fn the_patch_to_download_gives_the_image_that_was_tested() {
    let [s, o] = images();
    assert_eq!(s.sha256(), "50c00fc44b3122e54e9e6ea7273519df1b1d05f136d5313120e10d7eb5b03b84");
    assert_eq!(o.sha256(), "b197a6c73132b6b2bcf67a58e2355eb60a05a7fc55553649da4e087734c43420");
    assert_eq!((s.block_count(), o.block_count()), (104, 120));
    assert_eq!(o.label(), "RT95-Open 0.7.0");
    assert!(s.is_stock() && !o.is_stock());
}

#[test]
fn flashes_every_byte_with_and_without_echo() {
    for image in images() {
        for echo in [true, false] {
            let mut r = Radio::updating(echo);
            let (res, p) = run(&mut r, &image);
            assert_eq!(res, Ok(()));
            assert_eq!(&r.flash[..image.data().len()], image.data());
            let end = image.block_count() * 1024;
            assert!(r.flash[image.data().len()..end].iter().all(|b| *b == 0));
            assert!(r.flash[end..].iter().all(|b| *b == 0xEE), "wrote past the image");
            assert!(r.ended);
            assert_eq!(p.first(), Some(&(0, image.block_count())));
            assert_eq!(p.last(), Some(&(image.block_count(), image.block_count())));
            assert_eq!(r.sent.len(), 1 + image.block_count() + 1);
        }
    }
}

#[test]
fn a_block_is_sent_again_and_then_given_up() {
    let [_, image] = images();
    for how in [Trouble::Nak, Trouble::Silence] {
        let mut r = Radio::updating(true);
        r.trouble = Some((50, 3, how));
        assert_eq!(run(&mut r, &image).0, Ok(()));
        assert_eq!(&r.flash[..image.data().len()], image.data());

        let mut r = Radio::updating(true);
        r.trouble = Some((50, 4, how));
        assert_eq!(run(&mut r, &image).0, Err(Stopped { fault: Fault::Refused { block: 50, of: 120 }, written: true }));
        assert!(!r.ended, "must not say the image is complete");
        assert_eq!(r.sent.len(), 1 + 49 + 4);
    }
}

#[test]
fn stops_at_once_on_a_bad_echo_or_a_pulled_cable() {
    let [_, image] = images();
    let mut r = Radio::updating(true);
    r.trouble = Some((7, 1, Trouble::BadEcho));
    assert_eq!(run(&mut r, &image).0, Err(Stopped { fault: Fault::BadEcho, written: true }));
    assert_eq!(r.sent.len(), 1 + 7);
    assert!(!r.ended);

    let mut r = Radio::updating(true);
    r.trouble = Some((7, 1, Trouble::Unplugged));
    let Err(Stopped { fault: Fault::Port(_), written: true }) = run(&mut r, &image).0 else { panic!() };

    // And it can be flashed again from the start afterwards.
    r.sent.clear();
    assert_eq!(run(&mut r, &image).0, Ok(()));
    assert_eq!(&r.flash[..image.data().len()], image.data());
}

#[test]
fn nothing_is_written_unless_the_update_mode_answers() {
    let [_, image] = images();
    let mut r = Radio::updating(true);
    r.deaf_hellos = 9;
    assert_eq!(run(&mut r, &image).0, Err(Stopped { fault: Fault::Silent, written: false }));
    assert_eq!(r.sent, vec![b"PROGRAM".to_vec(); 3]);

    let mut r = Radio::updating(true);
    r.deaf_hellos = 2;
    assert_eq!(run(&mut r, &image).0, Ok(()));

    let mut r = Radio::normal();
    assert_eq!(run(&mut r, &image).0, Err(Stopped { fault: Fault::NormalMode, written: false }));
    assert_eq!(r.sent, vec![b"PROGRAM".to_vec()]);
}

#[test]
fn a_radio_that_restarts_without_a_last_word_counts_as_done() {
    let [_, image] = images();
    let mut r = Radio::updating(true);
    r.silent_end = true;
    assert_eq!(run(&mut r, &image).0, Ok(()));
    let mut r = Radio::updating(true);
    r.dead_after = Some(121);
    assert_eq!(run(&mut r, &image).0, Ok(()));
}

#[test]
fn checks_the_radio_and_always_says_goodbye() {
    let mut r = Radio::normal();
    assert_eq!(check_radio(&mut r, FAST), Ok("RT95-P, version V100".into()));
    assert_eq!(r.sent, vec![b"PROGRAM".to_vec(), vec![2], b"END".to_vec()]);

    // Slow to wake up after the last program that used it.
    let mut r = Radio::normal();
    r.deaf_hellos = 3;
    assert!(check_radio(&mut r, FAST).is_ok());
    assert_eq!(r.sent.last().unwrap(), b"END");

    let mut r = Radio::normal();
    r.deaf_hellos = 99;
    assert_eq!(check_radio(&mut r, FAST), Err(Fault::Silent));
    assert_eq!(r.sent.last().unwrap(), b"END");

    // The first version of this radio, which this firmware would break.
    let mut r = Radio::normal();
    r.id = b"IRT95\0\0\0\x01V100\0\0\x06".to_vec();
    assert_eq!(check_radio(&mut r, FAST), Err(Fault::WrongRadio("\"RT95 V100\"".into())));
    assert_eq!(r.sent.last().unwrap(), b"END");
}

fn patch_with(change: impl Fn(&mut serde_json::Value)) -> Result<Image, String> {
    let mut v: serde_json::Value = serde_json::from_slice(OPEN).unwrap();
    change(&mut v);
    Image::patched(&stock(), &Patch::parse(v.to_string().as_bytes())?)
}

#[test]
fn a_changed_or_wrong_patch_is_refused() {
    use serde_json::json;
    assert!(patch_with(|_| {}).is_ok());
    let refused = |f: fn(&mut serde_json::Value)| patch_with(f).err().expect("must be refused");
    refused(|v| v["name"] = json!("retevis-rt95-main-firmware"));
    refused(|v| v["format"] = json!(2));
    refused(|v| v["stock"][".CDD"]["sha256"] = json!("00"));
    refused(|v| v["result"][".CDD"]["sha256"] = json!("00"));
    refused(|v| v["append"]["offset"] = json!(105_632));
    refused(|v| v["append"]["hex"] = json!("zz"));
    refused(|v| v["append"]["hex"] = json!("00".repeat(20_000)));
    refused(|v| v["hooks"][0]["hex"] = json!("00000000"));
    refused(|v| v["hooks"][0]["original"] = json!("00000000"));
    refused(|v| v["hooks"][0]["offset"] = json!(9_999_999));
    refused(|v| v["hooks"][0]["offset"] = json!(u64::MAX));
    let e = refused(|v| v["hooks"][0] = json!({"offset": 0x15362, "original": "3935", "hex": "3936"}));
    assert!(e.contains("model name"), "{e}");
    let e = refused(|v| v["hooks"][0] = json!({"offset": 4, "original": "00000000", "hex": "00000000"}));
    assert!(e.contains("start-up"), "{e}");
}

#[test]
fn a_damaged_or_other_stock_file_is_refused() {
    let zip = stock().to_zip().unwrap();
    assert!(Stock::from_zip(io::Cursor::new(zip.clone())).is_ok(), "the kept copy must open again");
    for at in [zip.len() / 4, zip.len() / 2] {
        let mut z = zip.clone();
        z[at] ^= 1;
        assert!(Stock::from_zip(io::Cursor::new(z)).is_err());
    }
    assert!(Stock::from_zip(io::Cursor::new(b"hello".to_vec())).is_err());
    let main = std::env::var("RT95_MAIN_ZIP").expect("set RT95_MAIN_ZIP to the main-board zip");
    assert!(Stock::from_path(main.as_ref()).is_err(), "main-board firmware must be refused");
}

const LOUD: Sounds = Sounds { boot: true, transfer: 0, keys: true, volume: 3 };

/// Runs `save` and makes sure that whatever happened, only the two bytes can be different, only their own bits, and that
/// the radio was let go again.
fn save(r: &mut Radio, s: Sounds) -> Result<String, Fault> {
    let before = r.memory.clone();
    let res = settings::save(r, FAST, s);
    for (i, (a, b)) in before.iter().zip(&r.memory).enumerate() {
        assert!(a == b || i == 0x3200 || i == 0x3203, "byte {i:x} changed");
    }
    assert_eq!(before[0x3200] & !7, r.memory[0x3200] & !7, "the other bits of the volume's byte");
    assert_eq!(before[0x3203] % 10, r.memory[0x3203] % 10, "the colour");
    if r.sent.last().is_some_and(|m| m != b"END") {
        assert!(matches!(res, Err(Fault::Port(_))), "always says goodbye");
    }
    res
}

#[test]
fn reads_the_sound_settings() {
    for echo in [true, false] {
        for (volume, sum, want) in [
            (0xA3, 2, LOUD),
            (5, 134, Sounds { transfer: 3, keys: false, volume: 5, ..LOUD }),
            (0, 199, Sounds { boot: false, transfer: 4, keys: false, volume: 0 }),
            (3, 255, Sounds { boot: false, ..LOUD }),
        ] {
            let mut r = Radio::set(volume, sum);
            r.echo = echo;
            let before = r.memory.clone();
            assert_eq!(settings::read(&mut r, FAST), Ok(("RT95-P, version V100".into(), want)));
            assert_eq!(r.sent, vec![b"PROGRAM".to_vec(), vec![2], b"R\x32\x00\x10".to_vec(), b"END".to_vec()]);
            assert!(r.memory == before);
            assert!(r.out.is_empty(), "nothing is left on the line for the next visit");
        }
    }
}

#[test]
fn saves_every_choice_with_and_without_echo() {
    for i in 0..120u8 {
        let s = Sounds { boot: i % 2 == 0, keys: i / 2 % 2 == 0, transfer: i / 4 % 5, volume: i / 20 };
        for (echo, volume, sum) in [(true, 0xFB, 7), (false, 0x02, 255), (true, 0xFF, 255), (true, 0x55, 163)] {
            let mut r = Radio::set(volume, sum);
            r.echo = echo;
            assert_eq!(save(&mut r, s), Ok("RT95-P, version V100".into()));
            assert_eq!(settings::read(&mut r, FAST).unwrap().1, s);
            // Again: they are there already, so nothing is written.
            r.sent.clear();
            assert!(save(&mut r, s).is_ok());
            assert_eq!((r.asked(b'R'), r.asked(b'W')), (1, 0));
        }
    }
}

#[test]
fn writes_once_and_reads_it_back() {
    let mut r = Radio::set(0x83, 4);
    assert!(save(&mut r, Sounds { transfer: 3, keys: false, volume: 1, ..LOUD }).is_ok());
    assert_eq!((r.memory[0x3200], r.memory[0x3203]), (0x81, 134));
    let mut block = b"W\x32\x00\x10".to_vec();
    block.extend(&r.memory[0x3200..0x3210]);
    block.push(block[1..].iter().fold(0, |a: u8, b| a.wrapping_add(*b)));
    block.push(6);
    let ask = b"R\x32\x00\x10".to_vec();
    assert_eq!(r.sent, vec![b"PROGRAM".to_vec(), vec![2], ask.clone(), block, ask, b"END".to_vec()]);

    // 255 (never set) is left alone as long as nothing changes, volume included.
    let mut r = Radio::set(3, 255);
    assert!(save(&mut r, Sounds { boot: false, ..LOUD }).is_ok());
    assert_eq!((r.memory[0x3203], r.asked(b'W')), (255, 0));
    assert!(save(&mut r, Sounds { boot: false, volume: 4, ..LOUD }).is_ok());
    assert_eq!((r.memory[0x3200], r.memory[0x3203]), (4, 55));
}

#[test]
fn never_writes_after_a_read_that_was_not_clean() {
    let new = Sounds { transfer: 2, ..LOUD };
    for how in [Memory::BadSum, Memory::Changed, Memory::Elsewhere, Memory::Cut, Memory::Silence, Memory::BadEcho] {
        // Noise that goes away costs a second and a third try.
        let mut r = Radio::set(3, 0);
        r.reads = (2, how);
        assert!(save(&mut r, new).is_ok(), "{how:?}");
        assert_eq!((r.asked(b'R'), r.asked(b'W'), r.memory[0x3203]), (4, 1, 20), "{how:?}");

        let mut r = Radio::set(3, 0);
        r.reads = (99, how);
        let want = match how {
            Memory::Silence | Memory::Cut => Fault::Silent,
            Memory::BadEcho => Fault::BadEcho,
            _ => Fault::Strange("its settings arrived damaged".into()),
        };
        assert_eq!(settings::read(&mut r, FAST), Err(want.clone()));
        assert_eq!(r.sent.last().unwrap(), b"END");
        assert_eq!(save(&mut r, new), Err(want), "{how:?}");
        assert_eq!((r.asked(b'W'), r.memory[0x3203]), (0, 0), "{how:?}");
    }
    let mut r = Radio::set(3, 0);
    r.reads = (1, Memory::Unplugged);
    let Err(Fault::Port(_)) = save(&mut r, new) else { panic!() };
    assert_eq!(r.asked(b'W'), 0);
}

#[test]
fn a_write_that_does_not_stick_is_an_error() {
    let new = Sounds { transfer: 2, ..LOUD };
    for (how, want) in [
        (Memory::Forgets, Fault::Strange("it did not keep the new settings".into())),
        (Memory::Nak, Fault::Strange("0a to the settings".into())),
        (Memory::Silence, Fault::Silent),
        (Memory::BadEcho, Fault::BadEcho),
    ] {
        let mut r = Radio::set(3, 0);
        r.writes = (99, how);
        assert_eq!(save(&mut r, new), Err(want), "{how:?}");
        assert_eq!(r.sent.last().unwrap(), b"END");
        assert!(r.asked(b'W') <= 3);

        let mut r = Radio::set(3, 0);
        r.writes = (1, how);
        assert!(save(&mut r, new).is_ok(), "{how:?}: the second time it works");
        assert_eq!(r.memory[0x3203], 20);
    }
    let mut r = Radio::set(3, 0);
    r.writes = (1, Memory::Unplugged);
    let Err(Fault::Port(_)) = save(&mut r, new) else { panic!() };
    // It takes the write, but what comes back afterwards can't be trusted.
    let mut r = Radio::set(3, 0);
    r.dead_after = Some(4);
    let Err(Fault::Port(_)) = save(&mut r, new) else { panic!() };
}

#[test]
fn another_radio_is_never_asked_for_its_settings() {
    for id in [b"IRT95\0\0\0\x01V100\0\0\x06", b"IRT95-P\0\x01V200\0\0\x06", b"I778UV\0\0\x01V100\0\0\x06"] {
        let mut r = Radio::set(3, 0);
        r.id = id.to_vec();
        let Err(Fault::WrongRadio(_)) = settings::read(&mut r, FAST) else { panic!() };
        let Err(Fault::WrongRadio(_)) = save(&mut r, Sounds { volume: 1, ..LOUD }) else { panic!() };
        assert_eq!(r.asked(b'R') + r.asked(b'W'), 0);
    }
    // A radio in update mode, one that is off, and settings that don't exist.
    let mut r = Radio::updating(true);
    r.memory = vec![0; 0x8000];
    let Err(Fault::Strange(_)) = save(&mut r, LOUD) else { panic!() };
    assert_eq!(r.asked(b'R') + r.asked(b'W'), 0);
    let mut r = Radio::normal();
    r.deaf_hellos = 99;
    assert_eq!(save(&mut r, LOUD), Err(Fault::Silent));
    assert_eq!(r.asked(b'R') + r.asked(b'W'), 0);
    for s in [Sounds { volume: 6, ..LOUD }, Sounds { transfer: 5, ..LOUD }] {
        let mut r = Radio::normal();
        let Err(Fault::Strange(_)) = save(&mut r, s) else { panic!() };
        assert!(r.sent.is_empty());
    }
    // One that wakes up late, as after the restart that ends every visit.
    let mut r = Radio::set(3, 0);
    r.deaf_hellos = 3;
    assert!(save(&mut r, Sounds { volume: 1, ..LOUD }).is_ok());
    assert_eq!(r.memory[0x3200], 1);
}

/// Retevis offers the stock firmware as three downloads: zips with one file each. Browsers may add a number to the names.
#[test]
fn retevis_s_three_separate_downloads_are_enough() {
    use std::io::{Read, Write};
    let whole = std::fs::File::open(std::env::var("RT95_STOCK").expect("set RT95_STOCK to the stock zip")).unwrap();
    let mut whole = zip::ZipArchive::new(whole).unwrap();
    let dir = std::env::temp_dir().join(format!("rt95-three-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let names = ["RT95-LCD-NG-V1.41-20231202.CDD.zip", "RT95-LCD-NG-V1.41-20231202.CDI (1).zip", "RT95-LCD-NG-V1.41-20231202.spi.zip"];
    for (i, n) in names.iter().enumerate() {
        let mut data = Vec::new();
        whole.by_index(i).unwrap().read_to_end(&mut data).unwrap();
        // One or two of the three are not enough, wherever the user points.
        assert!(Stock::from_folder(&dir).is_err());
        let mut z = zip::ZipWriter::new(std::fs::File::create(dir.join(n)).unwrap());
        z.start_file("inside", zip::write::SimpleFileOptions::default()).unwrap();
        z.write_all(&data).unwrap();
        z.finish().unwrap();
    }
    assert!(Stock::from_folder(&dir).is_ok());
    for n in names {
        assert!(Stock::from_path(&dir.join(n)).is_ok(), "{n}");
    }
    for n in names {
        std::fs::remove_file(dir.join(n)).unwrap();
    }
    std::fs::remove_dir(&dir).unwrap();
}
