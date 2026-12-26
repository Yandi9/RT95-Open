//! The parts of the flasher that do not draw anything: checking files, talking to the radio, finding the cable, and what can be chosen.
//!
//! Only the front panel (the "LCD" processor) is ever written. There is no code here that builds or sends a
//! main-board (RF CPU) image.

pub mod finder;
pub mod firmware;
pub mod link;
pub mod look;
pub mod notices;
pub mod port;
pub mod settings;
pub mod sound;
