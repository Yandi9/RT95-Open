//! Reading and saving the sound settings with the real firmware, Retevis's and RT95-Open, running in rt95-open's emulator.
//!
//! Takes two minutes, and needs RT95_OPEN=folder of the rt95-open project and Python with the unicorn package, so it only runs when
//! asked for: `cargo test --test emulator -- --ignored`

use std::io::{self, Read, Write};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{Receiver, RecvTimeoutError, channel};
use std::time::Duration;

use rt95flash::firmware::{Image, Patch, Stock};
use rt95flash::link::{Times, Wire, check_radio};
use rt95flash::look::Look;
use rt95flash::settings::{self, Sounds};

/// The emulated radio is slower than a real one, above all when it restarts.
const PATIENT: Times = Times {
    hello: Duration::from_secs(120),
    first_block: Duration::from_secs(1),
    block: Duration::from_secs(1),
    end: Duration::from_secs(1),
    pause: Duration::from_millis(10),
};

struct Emulated {
    child: Child,
    from: Receiver<u8>,
    sent: Vec<Vec<u8>>,
    report: std::path::PathBuf,
}

impl Emulated {
    fn new(open: &str, name: &str, image: &Image, bytes: &[&str]) -> Emulated {
        let dir = std::env::temp_dir().join(format!("rt95-emulated-{}-{name}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let (firmware, report) = (dir.join("firmware.bin"), dir.join("report.json"));
        std::fs::write(&firmware, image.data()).unwrap();
        let mut child = Command::new("python3")
            .arg(concat!(env!("CARGO_MANIFEST_DIR"), "/tests/emulated_radio.py"))
            .args([open.as_ref(), firmware.as_os_str(), report.as_os_str()])
            .args(bytes)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .expect("python3 starts");
        let (to, from) = channel();
        let out = io::BufReader::new(child.stdout.take().unwrap());
        std::thread::spawn(move || out.bytes().map_while(Result::ok).for_each(|b| _ = to.send(b)));
        Emulated { child, from, sent: vec![], report }
    }

    /// Switches it off, and returns what happened to its memory chip.
    fn finish(mut self) -> Report {
        drop(self.child.stdin.take());
        assert!(self.child.wait().unwrap().success());
        let r: Report = serde_json::from_slice(&std::fs::read(&self.report).unwrap()).unwrap();
        let _ = std::fs::remove_dir_all(self.report.parent().unwrap());
        assert!(r.alive, "the radio is back on its channel screen");
        r
    }
}

#[derive(serde::Deserialize)]
struct Report {
    /// Address, before, after
    changed: Vec<(usize, u8, u8)>,
    /// Address, length
    writes: Vec<(usize, usize)>,
    alive: bool,
}

impl Wire for Emulated {
    fn write(&mut self, data: &[u8]) -> io::Result<()> {
        self.sent.push(data.to_vec());
        let to = self.child.stdin.as_mut().unwrap();
        to.write_all(data)?;
        to.flush()
    }
    fn read(&mut self, buf: &mut [u8], wait: Duration) -> io::Result<usize> {
        match self.from.recv_timeout(wait) {
            Ok(b) => {
                buf[0] = b;
                Ok(1)
            }
            Err(RecvTimeoutError::Timeout) => Ok(0),
            Err(e) => Err(io::Error::other(e)),
        }
    }
    fn clear(&mut self) -> io::Result<()> {
        while self.from.try_recv().is_ok() {}
        Ok(())
    }
}

/// What the radio says by itself when it has started again comes after its END; the app has left by then, or asks again.
fn restarted(r: &mut Emulated) {
    let mut b = [0];
    assert_eq!(r.read(&mut b, Duration::from_secs(120)).unwrap(), 1, "it says something when it starts");
    while r.read(&mut b, Duration::from_millis(1500)).unwrap() == 1 {}
}

fn visit(name: &str, image: &Image) {
    let open = std::env::var("RT95_OPEN").expect("set RT95_OPEN to the folder of rt95-open");
    // Volume 3 with other bits set in its byte, and colour 4 with nothing else.
    let mut r = Emulated::new(&open, name, image, &["3200=A3", "3203=04"]);
    let was = Sounds { boot: true, transfer: 0, keys: true, volume: 3 };
    assert_eq!(settings::read(&mut r, PATIENT), Ok(("RT95-P, version V100".into(), was)));
    restarted(&mut r);
    let new = Sounds { boot: false, transfer: 3, keys: false, volume: 1 };
    assert_eq!(settings::save(&mut r, PATIENT, new), Ok("RT95-P, version V100".into()));
    restarted(&mut r);
    // A second time there is nothing to write, and the radio has kept it through its restart.
    r.sent.clear();
    assert!(settings::save(&mut r, PATIENT, new).is_ok());
    assert!(r.sent.iter().all(|m| m[0] != b'W'));
    restarted(&mut r);
    assert_eq!(check_radio(&mut r, PATIENT), Ok("RT95-P, version V100".into()));
    let end = r.finish();
    assert_eq!(end.changed, [(0x3200, 0xA3, 0xA1), (0x3203, 4, 4 + 30 + 50 + 100)], "nothing else in 32 KB");
    assert_eq!(end.writes, [(0x3200, 16)]);
}

fn stock() -> Stock {
    let p = std::env::var("RT95_STOCK").expect("set RT95_STOCK to the stock zip");
    Stock::from_path(p.as_ref()).unwrap()
}

#[test]
#[ignore = "needs RT95_OPEN"]
fn settings_of_a_radio_with_retevis_s_firmware() {
    visit("stock", &Image::stock(&stock()).unwrap());
}

#[test]
#[ignore = "needs RT95_OPEN"]
fn settings_of_a_radio_with_rt95_open() {
    visit("open", &Image::patched(&stock(), &Patch::built_in()).unwrap());
    visit("other", &Image::patched(&stock(), &Look { scene: 8, pc: 5, tune: 3 }.patch().unwrap()).unwrap());
}
