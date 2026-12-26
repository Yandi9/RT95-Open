//! Plays the radio's animations in the window, 25 pictures a second, each part with its sound.
//!
//! Pictures and sounds are unpacked on a thread of their own. The newest wish counts: older ones that are not ready are dropped.

use std::cell::RefCell;
use std::collections::VecDeque;
use std::sync::Arc;
use std::sync::mpsc::{Receiver, Sender, channel};
use std::time::{Duration, Instant};

use rt95flash::look::{self, Clip, H, W};
use rt95flash::sound;
use slint::{ComponentHandle, Image, Rgb8Pixel, SharedPixelBuffer, Timer, TimerMode, Weak};

use crate::App;

const PICTURE: Duration = Duration::from_millis(40);

#[derive(Clone, Copy, Debug)]
pub enum Wish {
    /// `tune` None: without sound.
    StartUp { scene: u8, tune: Option<u8> },
    /// First how it looks when a computer reads the radio, then when it writes. `sound` None: without sound.
    Computer { pc: u8, sound: Option<u8> },
}

struct Part {
    /// What is going on, when it has more than one part.
    what: &'static str,
    clip: Arc<Clip>,
    samples: Vec<i16>,
}

struct Show {
    parts: VecDeque<Part>,
    began: Instant,
    shown: Option<usize>,
}

struct Player {
    wishes: Sender<(u64, Wish)>,
    number: u64,
    show: Option<Show>,
    timer: Timer,
    ui: Weak<App>,
}

thread_local! {
    static PLAYER: RefCell<Option<Player>> = const { RefCell::new(None) };
}

fn with<R>(f: impl FnOnce(&mut Player) -> R) -> Option<R> {
    PLAYER.with(|p| p.borrow_mut().as_mut().map(f))
}

pub fn set_up(ui: &App) {
    let (wishes, todo) = channel();
    let weak = ui.as_weak();
    std::thread::spawn({
        let weak = weak.clone();
        move || unpack(todo, weak)
    });
    PLAYER.with(|p| *p.borrow_mut() = Some(Player { wishes, number: 0, show: None, timer: Timer::default(), ui: weak }));
}

/// Starts as soon as the pictures are there. What was playing goes on until then, but its sound stops now.
pub fn play(wish: Wish) {
    sound::stop();
    with(|p| {
        p.number += 1;
        let _ = p.wishes.send((p.number, wish));
        if let Some(ui) = p.ui.upgrade() {
            ui.set_loading(true);
        }
    });
}

pub fn stop() {
    sound::stop();
    with(|p| {
        p.number += 1;
        p.show = None;
        p.timer.stop();
        if let Some(ui) = p.ui.upgrade() {
            ui.set_loading(false);
            ui.set_now_part("".into());
        }
    });
}

fn unpack(todo: Receiver<(u64, Wish)>, weak: Weak<App>) {
    // The last few, so going back and forth is quick. One takes a few megabytes.
    let mut kept: VecDeque<((u8, u8), Arc<Clip>)> = VecDeque::new();
    while let Ok(mut got) = todo.recv() {
        while let Ok(newer) = todo.try_recv() {
            got = newer;
        }
        let (number, wish) = got;
        let mut clip = |key: (u8, u8), make: &dyn Fn() -> Clip| -> Arc<Clip> {
            if let Some((_, c)) = kept.iter().find(|(k, _)| *k == key) {
                return c.clone();
            }
            let c = Arc::new(make());
            kept.push_back((key, c.clone()));
            if kept.len() > 6 {
                kept.pop_front();
            }
            c
        };
        let parts: Vec<Part> = match wish {
            Wish::StartUp { scene, tune } => {
                vec![Part { what: "", clip: clip((0, scene), &|| look::scene_clip(scene)), samples: tune.map_or_else(Vec::new, |t| sound::start_up(scene, t)) }]
            }
            Wish::Computer { pc, sound: kind } => [false, true]
                .map(|w| Part { what: if w { "A computer writes to it" } else { "A computer reads it" }, clip: clip((1 + u8::from(w), pc), &|| look::pc_clip(pc, w)), samples: kind.map_or_else(Vec::new, |k| sound::transfer(k, w)) })
                .into(),
        };
        let gone = weak.upgrade_in_event_loop(move |ui| {
            with(|p| {
                if p.number != number {
                    return;
                }
                ui.set_loading(false);
                p.show = Some(Show { parts: parts.into(), began: Instant::now(), shown: None });
                p.timer.start(TimerMode::Repeated, Duration::from_millis(10), tick);
            });
            tick();
        });
        if gone.is_err() {
            return;
        }
    }
}

/// Shows the picture that belongs to this moment, so a slow computer skips pictures and stays in step with the sound.
fn tick() {
    let mut start = None;
    with(|p| {
        let Some(show) = p.show.as_mut() else { return };
        let Some(part) = show.parts.front_mut() else { return };
        if show.shown.is_none() {
            show.began = Instant::now();
            start = Some(std::mem::take(&mut part.samples));
            if let Some(ui) = p.ui.upgrade() {
                ui.set_now_part(part.what.into());
            }
        }
        let at = (show.began.elapsed().as_millis() / PICTURE.as_millis()) as usize;
        let count = part.clip.frames.len();
        let index = at.min(count.saturating_sub(1));
        if show.shown != Some(index)
            && let (Some(ui), Some(frame)) = (p.ui.upgrade(), part.clip.frames.get(index))
        {
            ui.set_frame(picture(frame));
        }
        show.shown = Some(index);
        if at >= count {
            show.parts.pop_front();
            show.shown = None;
            // The last picture stays.
            if show.parts.is_empty() {
                p.show = None;
                p.timer.stop();
            }
        }
    });
    if let Some(s) = start
        && !s.is_empty()
    {
        sound::play(s);
    }
}

fn picture(frame: &[u16]) -> Image {
    let mut b = SharedPixelBuffer::<Rgb8Pixel>::new(W as u32, H as u32);
    for (to, from) in b.make_mut_slice().iter_mut().zip(frame) {
        let (r, g, bl) = (from >> 11, from >> 5 & 63, from & 31);
        *to = Rgb8Pixel { r: (r << 3 | r >> 2) as u8, g: (g << 2 | g >> 4) as u8, b: (bl << 3 | bl >> 2) as u8 };
    }
    Image::from_rgb8(b)
}
