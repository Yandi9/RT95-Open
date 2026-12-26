//! What is said over the cable.
//!
//! Three short conversations are possible, and nothing else can be sent:
//!
//! * [`check_radio`], with the radio on normally at 9,600 baud: `PROGRAM`, `02`, `END`. It reads the model and version.
//! * The one in [`crate::settings`], which is the same with reads and writes of the 16 bytes at 0x3200 in the middle.
//! * [`flash`], with the front panel in update mode at 115,200 baud: `PROGRAM`, one frame for each kilobyte, `18`.
//!
//! The protocol was learned from the published notes of MM9PDY (Codeplug Studio and mm9pdy-firmware). See NOTICE.md.

use std::fmt;
use std::io;
use std::time::{Duration, Instant};

use crate::firmware::{BASE, BLOCK, Image, LIMIT};

pub const NORMAL_BAUD: u32 = 9_600;
pub const UPDATE_BAUD: u32 = 115_200;

const ACK: u8 = 0x06;
const END_OF_IMAGE: u8 = 0x18;
const FRAME: usize = 1032;
const SENDS: usize = 4;
/// The only piece of the radio's own memory that is ever read or written: 16 bytes with the sound settings in it.
pub const SETTINGS: u16 = 0x3200;
pub const SETTINGS_LEN: usize = 16;
/// `R` or `W`, the address and the length.
const SETTINGS_HEAD: [u8; 3] = [(SETTINGS >> 8) as u8, SETTINGS as u8, SETTINGS_LEN as u8];
/// Letter, address, length, 16 bytes, checksum, ACK.
const SETTINGS_FRAME: usize = 1 + 3 + SETTINGS_LEN + 2;

/// Waiting times. Tests make them shorter; the app always uses the default.
#[derive(Clone, Copy)]
pub struct Times {
    pub hello: Duration,
    pub first_block: Duration,
    pub block: Duration,
    pub end: Duration,
    pub pause: Duration,
}

impl Default for Times {
    fn default() -> Self {
        let s = Duration::from_secs;
        Times { hello: s(2), first_block: s(10), block: s(3), end: s(2), pause: s(1) }
    }
}

/// A serial line. `read` returns 0 when nothing came in time.
pub trait Wire {
    fn write(&mut self, data: &[u8]) -> io::Result<()>;
    fn read(&mut self, buf: &mut [u8], wait: Duration) -> io::Result<usize>;
    fn clear(&mut self) -> io::Result<()>;
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Fault {
    /// Nothing came back.
    Silent,
    /// The radio is on, but not in update mode.
    NormalMode,
    /// Another radio, or a first-version RT95.
    WrongRadio(String),
    /// The cable gave back something else than was sent.
    BadEcho,
    /// The radio did not take a block, even after sending it again.
    Refused { block: usize, of: usize },
    /// An answer that makes no sense here.
    Strange(String),
    /// The port stopped working (often: the cable was pulled out).
    Port(String),
}

/// Why it stopped, and whether any part of the firmware had already been sent.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Stopped {
    pub fault: Fault,
    pub written: bool,
}

impl fmt::Display for Fault {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        match self {
            Fault::Silent => write!(f, "The radio didn't answer."),
            Fault::NormalMode => write!(f, "The radio is on normally, not in update mode."),
            Fault::WrongRadio(m) => write!(f, "The radio calls itself {m}. This firmware is only for the RT95-P, version V100."),
            Fault::BadEcho => write!(f, "The cable gave back something other than what was sent. It may be loose or damaged."),
            Fault::Refused { block, of } => write!(f, "The radio did not take block {block} of {of}, even after {SENDS} tries."),
            Fault::Strange(s) => write!(f, "The radio gave an unexpected answer ({s})."),
            Fault::Port(s) => write!(f, "The cable's port stopped working ({s})."),
        }
    }
}

impl From<io::Error> for Fault {
    fn from(e: io::Error) -> Self {
        Fault::Port(e.to_string())
    }
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect::<Vec<_>>().join(" ")
}

#[derive(Clone, Copy, PartialEq)]
enum Talk {
    Check,
    Update,
    Settings,
}

/// The only way bytes reach the port. It refuses anything that doesn't belong in the conversation.
struct Line<'a> {
    wire: &'a mut dyn Wire,
    talk: Talk,
    echo: bool,
}

fn sum(frame: &[u8]) -> u16 {
    frame[1..=0x404].iter().fold(0u16, |a, b| a.wrapping_add(*b as u16))
}

fn frame(addr: u32, data: &[u8; BLOCK]) -> [u8; FRAME] {
    let mut f = [0u8; FRAME];
    f[0] = 1;
    f[1..5].copy_from_slice(&addr.to_le_bytes());
    f[5..5 + BLOCK].copy_from_slice(data);
    let s = sum(&f).to_le_bytes();
    f[0x405..0x407].copy_from_slice(&s);
    f[0x407] = ACK;
    f
}

/// The settings block as it goes over the cable, in both directions: `W`, where, how much, the bytes, their sum, ACK.
fn settings_frame(data: &[u8; SETTINGS_LEN]) -> [u8; SETTINGS_FRAME] {
    let mut f = [0u8; SETTINGS_FRAME];
    f[0] = b'W';
    f[1..4].copy_from_slice(&SETTINGS_HEAD);
    f[4..4 + SETTINGS_LEN].copy_from_slice(data);
    f[SETTINGS_FRAME - 2] = settings_sum(&f);
    f[SETTINGS_FRAME - 1] = ACK;
    f
}

fn settings_sum(f: &[u8]) -> u8 {
    f[1..SETTINGS_FRAME - 2].iter().fold(0u8, |a, b| a.wrapping_add(*b))
}

/// A whole, undamaged frame with the settings block, and nothing else.
fn is_settings_frame(m: &[u8]) -> bool {
    m.len() == SETTINGS_FRAME && m[0] == b'W' && m[1..4] == SETTINGS_HEAD && m[SETTINGS_FRAME - 2] == settings_sum(m) && m[SETTINGS_FRAME - 1] == ACK
}

fn allowed(talk: Talk, m: &[u8]) -> bool {
    match talk {
        Talk::Check => m == b"PROGRAM" || m == [2] || m == b"END",
        Talk::Settings => m == b"PROGRAM" || m == [2] || m == b"END" || (m.len() == 4 && m[0] == b'R' && m[1..] == SETTINGS_HEAD) || is_settings_frame(m),
        Talk::Update => {
            m == b"PROGRAM" || m == [END_OF_IMAGE] || {
                m.len() == FRAME && m[0] == 1 && m[FRAME - 1] == ACK && sum(m).to_le_bytes() == m[0x405..0x407] && {
                    let a = u32::from_le_bytes([m[1], m[2], m[3], m[4]]);
                    a >= BASE && a.is_multiple_of(BLOCK as u32) && a <= LIMIT - BLOCK as u32
                }
            }
        }
    }
}

impl Line<'_> {
    fn send(&mut self, m: &[u8]) -> Result<(), Fault> {
        if !allowed(self.talk, m) {
            return Err(Fault::Strange("the app tried to send something it must not".into()));
        }
        Ok(self.wire.write(m)?)
    }

    /// Exactly `n` bytes, or None when they did not all come in time.
    fn take(&mut self, n: usize, wait: Duration) -> Result<Option<Vec<u8>>, Fault> {
        let until = Instant::now() + wait;
        let mut got = vec![0u8; n];
        let mut have = 0;
        while have < n {
            let left = until.saturating_duration_since(Instant::now());
            if left.is_zero() {
                return Ok(None);
            }
            have += self.wire.read(&mut got[have..], left)?;
        }
        Ok(Some(got))
    }

    fn byte(&mut self, wait: Duration) -> Result<Option<u8>, Fault> {
        Ok(self.take(1, wait)?.map(|b| b[0]))
    }

    /// Sends, and reads back the cable's own echo when it has one. None: the line was silent.
    fn send_echoed(&mut self, m: &[u8], wait: Duration) -> Result<Option<()>, Fault> {
        self.send(m)?;
        if !self.echo {
            return Ok(Some(()));
        }
        match self.take(m.len(), wait)? {
            None => Ok(None),
            Some(e) if e == m => Ok(Some(())),
            Some(_) => Err(Fault::BadEcho),
        }
    }

    /// Sends `PROGRAM`, finds out if the cable echoes, and returns the first byte of the radio's answer.
    fn hello(&mut self, wait: Duration) -> Result<Option<u8>, Fault> {
        self.wire.clear()?;
        self.send(b"PROGRAM")?;
        let Some(first) = self.byte(wait)? else { return Ok(None) };
        if first != b'P' {
            self.echo = false;
            return Ok(Some(first));
        }
        match self.take(6, wait)? {
            None => Ok(None),
            Some(r) if r == b"ROGRAM" => {
                self.echo = true;
                self.byte(wait)
            }
            Some(_) => Err(Fault::BadEcho),
        }
    }
}

/// Reads the model and version of a radio that is on normally. Changes nothing.
/// `END` is always sent afterwards, so the radio leaves its computer mode again.
pub fn check_radio(wire: &mut dyn Wire, t: Times) -> Result<String, Fault> {
    let mut line = Line { wire, talk: Talk::Check, echo: false };
    let r = ask_model(&mut line, t);
    let bye = line.send(b"END");
    let m = r?;
    bye?;
    Ok(m)
}

fn ask_model(line: &mut Line, t: Times) -> Result<String, Fault> {
    // After an END the radio ignores PROGRAM for a few seconds, so it is asked more than once.
    let mut noise = None;
    for turn in 0..5 {
        if turn >= 3 {
            // Another program may have left the radio in its computer mode; this gets it out.
            line.send(b"END")?;
        }
        if turn > 0 {
            std::thread::sleep(t.pause);
        }
        match line.hello(t.hello)? {
            None => continue,
            Some(b'Q') => {}
            Some(ACK) => return Err(Fault::Strange("it seems to be in update mode".into())),
            Some(x) => {
                noise = Some(x);
                continue;
            }
        }
        match line.take(2, t.hello)? {
            Some(r) if r == [b'X', ACK] => {}
            Some(r) => return Err(Fault::Strange(format!("51 {}", hex(&r)))),
            None => continue,
        }
        if line.send_echoed(&[2], t.hello)?.is_none() {
            continue;
        }
        // 'I', model (7), a byte, version (6), and an ACK at the end.
        let Some(id) = line.take(16, t.hello)? else { continue };
        let text = |b: &[u8]| -> String {
            b.iter().take_while(|c| **c != 0).map(|c| if c.is_ascii_graphic() || *c == b' ' { *c as char } else { '?' }).collect()
        };
        let (model, version) = (text(&id[1..8]), text(&id[9..15]));
        let (model, version) = (model.trim(), version.trim());
        if id[0] != b'I' || id[15] != ACK {
            return Err(Fault::Strange(hex(&id)));
        }
        if model != "RT95-P" || version != "V100" {
            return Err(Fault::WrongRadio(format!("\"{model} {version}\"")));
        }
        return Ok(format!("{model}, version {version}"));
    }
    Err(noise.map_or(Fault::Silent, |x| Fault::Strange(hex(&[x]))))
}

/// The settings block of a radio that has just said it is an RT95-P, version V100.
pub(crate) struct SettingsBlock<'l, 'w> {
    line: &'l mut Line<'w>,
    wait: Duration,
}

impl SettingsBlock<'_, '_> {
    /// Reads the block. Only a complete answer with the right checksum counts.
    pub(crate) fn read(&mut self) -> Result<[u8; SETTINGS_LEN], Fault> {
        let mut ask = [b'R', 0, 0, 0];
        ask[1..].copy_from_slice(&SETTINGS_HEAD);
        self.retry(|b| {
            if b.line.send_echoed(&ask, b.wait)?.is_none() {
                return Err(Fault::Silent);
            }
            let f = b.line.take(SETTINGS_FRAME, b.wait)?.ok_or(Fault::Silent)?;
            if !is_settings_frame(&f) {
                return Err(Fault::Strange("its settings arrived damaged".into()));
            }
            Ok(f[4..4 + SETTINGS_LEN].try_into().expect("16 bytes"))
        })
    }

    /// Sends the block and waits until the radio says it has it. That is not yet proof: read it again to be sure.
    pub(crate) fn write(&mut self, data: &[u8; SETTINGS_LEN]) -> Result<(), Fault> {
        let f = settings_frame(data);
        self.retry(|b| {
            if b.line.send_echoed(&f, b.wait)?.is_none() {
                return Err(Fault::Silent);
            }
            match b.line.byte(b.wait)? {
                Some(ACK) => Ok(()),
                Some(x) => Err(Fault::Strange(format!("{} to the settings", hex(&[x])))),
                None => Err(Fault::Silent),
            }
        })
    }

    /// Reading or writing the same 16 bytes again does no harm, so noise on the line gets a second and a third chance.
    fn retry<T>(&mut self, mut job: impl FnMut(&mut Self) -> Result<T, Fault>) -> Result<T, Fault> {
        let mut tries = 0;
        loop {
            tries += 1;
            match job(self) {
                Err(e) if tries < 3 && !matches!(e, Fault::Port(_)) => self.line.wire.clear()?,
                r => return r,
            }
        }
    }
}

/// Asks the radio for its model, and only if it is the right one lets `job` at the settings block.
/// `END` is always sent afterwards. The radio then restarts; that is normal.
pub(crate) fn visit_settings<T>(wire: &mut dyn Wire, t: Times, job: impl FnOnce(&mut SettingsBlock) -> Result<T, Fault>) -> Result<(String, T), Fault> {
    let mut line = Line { wire, talk: Talk::Settings, echo: false };
    let r = ask_model(&mut line, t).and_then(|m| Ok((m, job(&mut SettingsBlock { line: &mut line, wait: t.hello })?)));
    let bye = line.send(b"END");
    // The radio says 06 to it. That is taken off the line here, so that a next visit can't mistake it for an answer.
    let _ = line.take(if line.echo { 4 } else { 1 }, t.hello.min(Duration::from_millis(100)));
    let r = r?;
    bye?;
    Ok(r)
}

/// Writes a whole image to a front panel that is in update mode. `progress(done, total)` is called after each block.
///
/// If it stops part way, the radio's update mode is still there: enter it again and flash again.
pub fn flash(wire: &mut dyn Wire, image: &Image, t: Times, progress: &mut dyn FnMut(usize, usize)) -> Result<(), Stopped> {
    let mut line = Line { wire, talk: Talk::Update, echo: false };
    let mut written = false;
    send_image(&mut line, image, t, progress, &mut written).map_err(|fault| Stopped { fault, written })
}

fn send_image(line: &mut Line, image: &Image, t: Times, progress: &mut dyn FnMut(usize, usize), written: &mut bool) -> Result<(), Fault> {
    let mut ready = false;
    for _ in 0..3 {
        match line.hello(t.hello)? {
            None => {}
            Some(ACK) => {
                ready = true;
                break;
            }
            Some(b'Q') => return Err(Fault::NormalMode),
            Some(x) => return Err(Fault::Strange(hex(&[x]))),
        }
    }
    if !ready {
        return Err(Fault::Silent);
    }

    let of = image.block_count();
    progress(0, of);
    for (i, (addr, data)) in image.blocks().enumerate() {
        let f = frame(addr, &data);
        let wait = if i == 0 { t.first_block } else { t.block };
        *written = true;
        let mut taken = false;
        for _ in 0..SENDS {
            if line.send_echoed(&f, wait)?.is_some() && line.byte(wait)? == Some(ACK) {
                taken = true;
                break;
            }
            line.wire.clear()?;
        }
        if !taken {
            return Err(Fault::Refused { block: i + 1, of });
        }
        progress(i + 1, of);
    }

    // Every block was accepted. The radio may restart before it answers this, so silence or a closed port is fine.
    let last = line.send_echoed(&[END_OF_IMAGE], t.end).and_then(|e| if e.is_some() { line.byte(t.end) } else { Ok(None) });
    match last {
        Ok(None) | Ok(Some(ACK)) | Err(Fault::Port(_)) => Ok(()),
        Ok(Some(x)) => Err(Fault::Strange(format!("{} at the end", hex(&[x])))),
        Err(e) => Err(e),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_known_messages_can_be_sent() {
        let good = frame(BASE, &[7; BLOCK]);
        assert!(allowed(Talk::Update, &good));
        assert!(allowed(Talk::Update, &frame(LIMIT - 1024, &[0; BLOCK])));
        for bad in [BASE - 1024, 0x0800_0000, LIMIT, BASE + 4, 0x2000_0000, u32::MAX - 1023] {
            assert!(!allowed(Talk::Update, &frame(bad, &[7; BLOCK])), "{bad:x}");
        }
        let mut broken = good;
        broken[100] ^= 1;
        assert!(!allowed(Talk::Update, &broken));
        assert!(!allowed(Talk::Update, b"END"));
        assert!(!allowed(Talk::Update, &[2]));
        assert!(!allowed(Talk::Update, b""));
        assert!(!allowed(Talk::Check, &good));
        assert!(!allowed(Talk::Check, &[0x18]));
        assert!(!allowed(Talk::Check, b"W\0\0\x10"));
    }

    #[test]
    fn only_the_settings_block_can_be_read_or_written() {
        let good = settings_frame(&[7; SETTINGS_LEN]);
        for m in [&b"PROGRAM"[..], &[2], b"END", b"R\x32\x00\x10", &good] {
            assert!(allowed(Talk::Settings, m), "{m:x?}");
            assert!(!allowed(Talk::Update, m) || m == b"PROGRAM");
        }
        assert!(!allowed(Talk::Check, &good));
        assert!(!allowed(Talk::Check, b"R\x32\x00\x10"));
        // Every other address, with a right checksum.
        for at in (0..=u16::MAX).filter(|a| *a != SETTINGS) {
            let [h, l] = at.to_be_bytes();
            let mut f = good;
            (f[1], f[2]) = (h, l);
            f[SETTINGS_FRAME - 2] = settings_sum(&f);
            assert!(!allowed(Talk::Settings, &f) && !allowed(Talk::Settings, &[b'R', h, l, 16]), "{at:x}");
        }
        // Every single changed byte outside the 16, every wrong checksum, every other length.
        for i in (0..SETTINGS_FRAME).filter(|i| !(4..20).contains(i)) {
            for x in 1..=255 {
                let mut f = good;
                f[i] ^= x;
                assert!(!allowed(Talk::Settings, &f));
            }
        }
        for n in 0..SETTINGS_FRAME {
            assert!(!allowed(Talk::Settings, &good[..n]));
        }
        for bad in [&[0x18][..], &[6], b"", b"R", b"R\x32\x00\x20", b"R\x32\x00", b"R\x32\x00\x10\x00", b"W\x32\x00\x10", b"A\x32\x00\x10", &[good, good].concat()] {
            assert!(!allowed(Talk::Settings, bad), "{bad:x?}");
        }
        assert!(!allowed(Talk::Settings, &frame(BASE, &[7; BLOCK])));
    }
}
