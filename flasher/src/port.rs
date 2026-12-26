//! The programming cable: finding it and talking through it.

use std::io::{self, Read, Write};
use std::time::Duration;

use serialport::{ClearBuffer, DataBits, FlowControl, Parity, SerialPort, SerialPortType, StopBits};

use crate::link::Wire;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Cable {
    /// "COM13"
    pub port: String,
    /// What it seems to be, in plain words.
    pub what: String,
    /// The kind of cable sold for this radio (Prolific), so it is safe to pick it without asking.
    pub likely: bool,
}

/// Every serial port on this computer, the likeliest radio cable first.
pub fn cables() -> Vec<Cable> {
    let mut all: Vec<Cable> = serialport::available_ports()
        .unwrap_or_default()
        .into_iter()
        .map(|p| {
            let (what, likely) = match &p.port_type {
                SerialPortType::UsbPort(u) => match (u.vid, u.pid) {
                    (0x067b, _) => ("Prolific USB cable", true),
                    (0x1a86, _) => ("CH340 USB cable", false),
                    (0x0403, _) => ("FTDI USB cable", false),
                    // Also what many LoRa and MeshCore boards use, so never picked by itself.
                    (0x10c4, _) => ("CP210x USB device", false),
                    (0x303a, _) => ("ESP32 board", false),
                    _ => ("USB device", false),
                },
                SerialPortType::BluetoothPort => ("Bluetooth", false),
                _ => ("Serial port", false),
            };
            Cable { port: p.port_name, what: what.into(), likely }
        })
        .collect();
    // For a port that the computer doesn't list by itself (and for testing with a pretend radio).
    if let Ok(port) = std::env::var("RT95_PORT")
        && !all.iter().any(|c| c.port == port)
    {
        all.push(Cable { port, what: "set by RT95_PORT".into(), likely: true });
    }
    all.sort_by_key(|c| (!c.likely, c.what == "Bluetooth", c.port.len(), c.port.clone()));
    all
}

/// The cable to pick without asking: the only Prolific one. None when there is none, or more than one.
pub fn obvious(cables: &[Cable]) -> Option<usize> {
    let mut likely = cables.iter().enumerate().filter(|(_, c)| c.likely);
    match (likely.next(), likely.next()) {
        (Some((i, _)), None) => Some(i),
        _ => None,
    }
}

pub struct Port(Box<dyn SerialPort>);

impl Port {
    pub fn open(name: &str, baud: u32) -> Result<Port, String> {
        let port = serialport::new(name, baud)
            .data_bits(DataBits::Eight)
            .parity(Parity::None)
            .stop_bits(StopBits::One)
            .flow_control(FlowControl::None)
            .timeout(Duration::from_secs(3))
            .open()
            .map_err(|e| match e.kind() {
                serialport::ErrorKind::NoDevice => format!("{name} can't be opened. Another program may be using it, or the cable was unplugged."),
                serialport::ErrorKind::Io(io::ErrorKind::PermissionDenied) => format!("Another program is using {name}. Close CHIRP, NewChirp or the browser flasher and try again."),
                _ => format!("{name} can't be opened: {e}"),
            })?;
        let mut port = Port(port);
        // The cable takes its power from these two lines. A port without them is still worth trying.
        let _ = port.0.write_data_terminal_ready(true);
        let _ = port.0.write_request_to_send(true);
        std::thread::sleep(Duration::from_millis(150));
        port.clear().map_err(|e| format!("{name} stopped working: {e}"))?;
        Ok(port)
    }
}

impl Wire for Port {
    fn write(&mut self, data: &[u8]) -> io::Result<()> {
        // One limit covers reading and writing, and a block takes 90 ms to go out, so it is set again for each.
        self.0.set_timeout(Duration::from_secs(3))?;
        self.0.write_all(data)?;
        self.0.flush()
    }

    fn read(&mut self, buf: &mut [u8], wait: Duration) -> io::Result<usize> {
        self.0.set_timeout(wait.max(Duration::from_millis(1)))?;
        match self.0.read(buf) {
            Ok(n) => Ok(n),
            Err(e) if matches!(e.kind(), io::ErrorKind::TimedOut | io::ErrorKind::Interrupted | io::ErrorKind::WouldBlock) => Ok(0),
            Err(e) => Err(e),
        }
    }

    fn clear(&mut self) -> io::Result<()> {
        self.0.clear(ClearBuffer::Input)?;
        Ok(())
    }
}

impl Drop for Port {
    fn drop(&mut self) {
        // Closing throws away what has not left yet, so the last message gets a moment.
        let _ = self.0.flush();
        std::thread::sleep(Duration::from_millis(60));
    }
}
