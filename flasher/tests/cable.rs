//! The settings through a real serial port: tests/fake_radio.py at the other end of a virtual cable. Needs Python.
#![cfg(unix)]

use std::io::BufRead;
use std::process::{Command, Stdio};
use std::time::Duration;

use rt95flash::link::{Fault, NORMAL_BAUD, Times, UPDATE_BAUD};
use rt95flash::port::Port;
use rt95flash::settings::{self, Sounds};

#[test]
fn settings_over_a_virtual_cable() {
    let dir = std::env::temp_dir().join(format!("rt95-cable-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let (link, mode) = (dir.join("com"), dir.join("mode"));
    let is = |m: &str| std::fs::write(&mode, m).unwrap();
    is("normal");
    let mut radio = Command::new("python3")
        .arg(concat!(env!("CARGO_MANIFEST_DIR"), "/tests/fake_radio.py"))
        .args([&link, &mode, &dir.join("flash.bin")])
        .arg("0.1")
        .stdout(Stdio::piped())
        .spawn()
        .expect("python3 starts");
    let mut said = std::io::BufReader::new(radio.stdout.take().unwrap()).lines().map(Result::unwrap);
    assert!(said.next().unwrap().starts_with("ready"));

    let t = Times { hello: Duration::from_millis(400), pause: Duration::from_millis(100), ..Times::default() };
    let open = |baud| Port::open(link.to_str().unwrap(), baud).unwrap();
    let as_new = Sounds { boot: true, transfer: 0, keys: true, volume: 3 };
    let new = Sounds { boot: false, transfer: 3, keys: false, volume: 5 };
    let read = || settings::read(&mut open(NORMAL_BAUD), t).map(|r| r.1);
    let save = |s| settings::save(&mut open(NORMAL_BAUD), t, s);
    assert_eq!(read(), Ok(as_new));
    assert_eq!(save(new), Ok("RT95-P, version V100".into()));
    assert_eq!(read(), Ok(new));
    // One after the other without closing the port, while the radio is still restarting from the first.
    let mut wire = open(NORMAL_BAUD);
    let other = Sounds { transfer: 1, ..new };
    assert_eq!(settings::read(&mut wire, t).unwrap().1, new);
    assert!(settings::save(&mut wire, t, other).is_ok());
    assert!(settings::save(&mut wire, t, new).is_ok());
    drop(wire);
    is("badsum");
    assert_eq!(save(as_new), Err(Fault::Strange("its settings arrived damaged".into())));
    is("stuck");
    assert_eq!(save(as_new), Err(Fault::Strange("it did not keep the new settings".into())));
    is("old");
    let Err(Fault::WrongRadio(_)) = save(as_new) else { panic!() };
    is("off");
    assert_eq!(save(as_new), Err(Fault::Silent));
    is("update");
    assert_eq!(save(as_new), Err(Fault::Silent), "at 9,600 baud a radio in update mode hears nothing");
    let Err(Fault::Strange(_)) = settings::save(&mut open(UPDATE_BAUD), t, as_new) else { panic!() };
    is("normal");
    assert_eq!(read(), Ok(new), "none of that changed anything");

    radio.kill().unwrap();
    radio.wait().unwrap();
    let written: Vec<String> = said.filter(|l| l.starts_with("SETTINGS")).collect();
    assert_eq!(written.len(), 5, "three that worked, two that the radio forgot: {written:?}");
    std::fs::remove_dir_all(&dir).unwrap();
}
