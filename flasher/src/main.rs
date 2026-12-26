//! The window. Everything that matters for the radio is in the library (`firmware`, `link`, `port`).

#![windows_subsystem = "windows"]

mod choices;
mod player;

use std::cell::RefCell;
use std::path::{Path, PathBuf};
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant, SystemTime};

use rt95flash::finder;
use rt95flash::firmware::{Image, Patch, Stock};
use rt95flash::link::{self, Fault, Stopped, Times};
use rt95flash::look::{Look, PCVIEWS, SCENES, TUNES};
use rt95flash::notices;
use rt95flash::port::{self, Cable, Port};
use rt95flash::settings::{self, Sounds, TRANSFERS};
use slint::{CloseRequestResponse, ComponentHandle, Image as Picture, Model, ModelRc, Rgba8Pixel, SharedPixelBuffer, SharedString, Timer, TimerMode, VecModel, Weak};

use choices::Choices;
use player::Wish;

slint::include_modules!();

/// True while bytes are going to the radio. The window can't be closed then.
static WRITING: AtomicBool = AtomicBool::new(false);
static DIALOG: AtomicBool = AtomicBool::new(false);

// The pages, as the window numbers them.
const LOOK: i32 = 1;
const CHECK: i32 = 2;
const UPDATE: i32 = 3;
const WRITE: i32 = 4;
const RESULT: i32 = 5;
const SAVED: i32 = 6;

struct State {
    stock: Option<Stock>,
    built_in: Patch,
    file: Option<Patch>,
    choice: i32,
    image: Option<Image>,
    cables: Vec<Cable>,
    /// The port the user (or the app) picked, by name: the list can change at any time.
    port: Option<String>,
    choices: Choices,
    /// The sound settings on the radio, as the last check left them.
    on_radio: Sounds,
}

type Shared = Rc<RefCell<State>>;

fn main() -> Result<(), slint::PlatformError> {
    let ui = App::new()?;
    let built_in = Patch::built_in();
    ui.set_version(env!("CARGO_PKG_VERSION").into());
    ui.set_built_in_name(built_in.label().into());
    if let Some(d) = finder::app_folder() {
        ui.set_log_path(d.join("log.txt").display().to_string().into());
    }

    let state: Shared = Rc::new(RefCell::new(State {
        stock: None,
        built_in,
        file: None,
        choice: 0,
        image: None,
        cables: vec![],
        port: None,
        choices: choices::load(),
        on_radio: Choices::default().sounds,
    }));

    ui.on_dots(dots);
    player::set_up(&ui);
    let rows = |names: &mut dyn Iterator<Item = &str>| list(names.map(|n| (n, true)));
    ui.set_scenes(rows(&mut SCENES.iter().map(|s| s.0)));
    ui.set_pcviews(rows(&mut PCVIEWS.iter().map(|s| s.0)));
    ui.set_transfers(rows(&mut TRANSFERS.iter().copied()));
    show_choices(&ui, &state.borrow().choices, false);

    if let Some((stock, path)) = finder::find_stock() {
        accept_stock(&ui, &state, stock, &path);
    }
    rebuild(&ui, &state);
    list_cables(&ui, &state);

    wire_up(&ui, &state);

    // Cables come and go, so the list is refreshed all the time, except while the port is in use.
    let every = Timer::default();
    every.start(TimerMode::Repeated, Duration::from_millis(1000), {
        let (weak, state) = (ui.as_weak(), state.clone());
        let mut turn = 0u32;
        move || {
            // Downloaded while the app is open, the stock file is found by itself.
            turn += 1;
            if turn % 3 == 0
                && let Some(ui) = weak.upgrade()
                && ui.get_page() == 0
                && !ui.get_stock_ok()
                && let Some((stock, path)) = finder::find_stock()
            {
                accept_stock(&ui, &state, stock, &path);
                rebuild(&ui, &state);
            }
            if let Some(ui) = weak.upgrade()
                && !ui.get_checking()
                && (CHECK..=UPDATE).contains(&ui.get_page())
            {
                list_cables(&ui, &state);
            }
        }
    });

    // Once the window is there, its scale is known.
    Timer::single_shot(Duration::ZERO, {
        let weak = ui.as_weak();
        move || {
            if let Some(ui) = weak.upgrade() {
                fit(&ui);
            }
        }
    });
    ui.run()
}

/// On a small screen the window would reach under the taskbar, so it is made smaller. The layout works down to 1060 x 640.
fn fit(_ui: &App) {
    #[cfg(windows)]
    unsafe {
        use windows_sys::Win32::Foundation::RECT;
        use windows_sys::Win32::UI::WindowsAndMessaging::{SPI_GETWORKAREA, SystemParametersInfoW};
        let mut free = RECT { left: 0, top: 0, right: 0, bottom: 0 };
        if SystemParametersInfoW(SPI_GETWORKAREA, 0, (&raw mut free).cast(), 0) == 0 {
            return;
        }
        let window = _ui.window();
        let title = (32.0 * window.scale_factor()) as i32;
        let (w, h) = ((free.right - free.left).max(1) as u32, (free.bottom - free.top - title).max(1) as u32);
        let now = window.size();
        if now.width > w || now.height > h {
            window.set_size(slint::PhysicalSize::new(now.width.min(w), now.height.min(h)));
            window.set_position(slint::PhysicalPosition::new(free.left + (w.saturating_sub(now.width) / 2) as i32, free.top));
        }
    }
}

fn wire_up(ui: &App, state: &Shared) {
    ui.on_choose({
        let (weak, state) = (ui.as_weak(), state.clone());
        move |n| {
            let Some(ui) = weak.upgrade() else { return };
            if n == 2 {
                pick_file(&weak, "RT95 patch", &["json"], |ui, path| with_state(|s| open_patch(ui, s, &path)));
                return;
            }
            state.borrow_mut().choice = n;
            forget_check(&ui);
            rebuild(&ui, &state);
        }
    });
    wire_up_look(ui, state);
    STATE.with(|s| *s.borrow_mut() = Some(state.clone()));

    ui.set_serial_ok(state.borrow().choices.serial_ok);
    ui.on_flip_serial({
        let (weak, state) = (ui.as_weak(), state.clone());
        move || {
            let Some(ui) = weak.upgrade() else { return };
            let mut s = state.borrow_mut();
            s.choices.serial_ok = !s.choices.serial_ok;
            ui.set_serial_ok(s.choices.serial_ok);
            choices::save(&s.choices);
        }
    });
    ui.on_open_downloads(|| open_page(DOWNLOADS));
    ui.on_choose_stock({
        let weak = ui.as_weak();
        move || {
            pick_file(&weak, "Retevis RT95 firmware", &["zip", "cdd", "cdi", "spi", "CDD", "CDI"], |ui, path| {
                with_state(|s| match Stock::from_path(&path) {
                    Ok(stock) => {
                        accept_stock(ui, s, stock, &path);
                        rebuild(ui, s);
                    }
                    Err(e) => ui.set_stock_error(e.into()),
                })
            })
        }
    });

    ui.on_go({
        let (weak, state) = (ui.as_weak(), state.clone());
        move |page| {
            let Some(ui) = weak.upgrade() else { return };
            if WRITING.load(Ordering::SeqCst) || (page != 0 && !state.borrow().choices.serial_ok) {
                return;
            }
            player::stop();
            match page {
                UPDATE => ui.set_answer(-1),
                CHECK => list_cables(&ui, &state),
                // Only the pictures at first. Sound comes when something is picked, or with "Play again".
                LOOK => {
                    ui.set_tab(0);
                    show_choices(&ui, &state.borrow().choices, false);
                    preview(&ui, &state, false);
                }
                SAVED => ui.set_saved(ModelRc::new(VecModel::from(in_words(&state.borrow().on_radio).map(SharedString::from).to_vec()))),
                _ => {}
            }
            ui.set_page(page);
        }
    });

    ui.on_pick_cable({
        let (weak, state) = (ui.as_weak(), state.clone());
        move |i| {
            let Some(ui) = weak.upgrade() else { return };
            let port = usize::try_from(i).ok().and_then(|i| state.borrow().cables.get(i).map(|c| c.port.clone()));
            use_port(&ui, &mut state.borrow_mut(), port);
            ui.set_cable(i);
        }
    });

    ui.on_check({
        let (weak, state) = (ui.as_weak(), state.clone());
        move || {
            let Some(ui) = weak.upgrade() else { return };
            let Some(port) = chosen_port(&ui, &state) else { return };
            // The sound settings only mean something to RT95-Open.
            let want = {
                let s = state.borrow();
                (s.choice == 0).then_some(s.choices)
            };
            forget_check(&ui);
            ui.set_checking(true);
            let weak = weak.clone();
            std::thread::spawn(move || {
                let r = std::panic::catch_unwind(|| check(&port, want)).unwrap_or_else(|_| Checked { model: Err("The app had a problem. Try again.".into()), sounds: None, now: None });
                note(&format!("check on {port}: {}", r.model.as_ref().unwrap_or_else(|e| e)));
                if let Some(s) = &r.sounds {
                    note(&format!("sounds: {}", s.as_ref().unwrap_or_else(|e| e)));
                }
                let _ = weak.upgrade_in_event_loop(move |ui| {
                    ui.set_checking(false);
                    if ui.get_closing() {
                        let _ = slint::quit_event_loop();
                        return;
                    }
                    ui.set_checked(r.model.is_ok());
                    if let Some(now) = r.now {
                        with_state(|s| s.borrow_mut().on_radio = now);
                    }
                    match r.model {
                        Ok(m) => ui.set_check_note(format!("This is an {m}. That's the right radio.").into()),
                        Err(e) => ui.set_check_error(e.into()),
                    }
                    match r.sounds {
                        Some(Ok(t)) => ui.set_sound_note(t.into()),
                        Some(Err(e)) => ui.set_sound_error(e.into()),
                        None => {}
                    }
                });
            });
        }
    });

    ui.on_write_it({
        let (weak, state) = (ui.as_weak(), state.clone());
        move || {
            let Some(ui) = weak.upgrade() else { return };
            // The one thing the app can't find out itself: P1 and P3 answer the same over the cable.
            if ui.get_answer() != 0 || !state.borrow().choices.serial_ok || WRITING.load(Ordering::SeqCst) {
                return;
            }
            let Some(port) = chosen_port(&ui, &state) else { return };
            let Some(image) = state.borrow().image.clone() else { return };
            start_writing(&ui, port, image);
        }
    });

    ui.on_use_stock({
        let (weak, state) = (ui.as_weak(), state.clone());
        move || {
            let Some(ui) = weak.upgrade() else { return };
            state.borrow_mut().choice = 1;
            rebuild(&ui, &state);
            ui.set_answer(-1);
            ui.set_page(UPDATE);
        }
    });
    ui.on_again({
        let weak = ui.as_weak();
        move || {
            if let Some(ui) = weak.upgrade() {
                player::stop();
                ui.set_answer(-1);
                forget_check(&ui);
                ui.set_page(0);
            }
        }
    });
    ui.on_licences({
        let weak = ui.as_weak();
        move || {
            let Some(ui) = weak.upgrade() else { return };
            ui.set_licences_note(match notices::save() {
                Some(path) => {
                    let _ = std::process::Command::new(if cfg!(windows) { "notepad.exe" } else { "xdg-open" }).arg(&path).spawn();
                    format!("Saved in {}", path.display()).into()
                }
                None => "They could not be saved on this computer.".into(),
            });
        }
    });
    ui.on_quit(|| {
        if !WRITING.load(Ordering::SeqCst) {
            let _ = slint::quit_event_loop();
        }
    });
    ui.window().on_close_requested({
        let weak = ui.as_weak();
        move || {
            if WRITING.load(Ordering::SeqCst) {
                if let Some(ui) = weak.upgrade() {
                    ui.set_hold_on(true);
                }
                return CloseRequestResponse::KeepWindowShown;
            }
            // Stopped in the middle, the radio would stay in its PC mode. So the window closes when the check is done.
            if let Some(ui) = weak.upgrade()
                && ui.get_checking()
            {
                ui.set_closing(true);
                return CloseRequestResponse::KeepWindowShown;
            }
            CloseRequestResponse::HideWindow
        }
    });
}

thread_local! {
    // File dialogs answer from another thread, through the event loop, where only the window can be passed along.
    static STATE: RefCell<Option<Shared>> = const { RefCell::new(None) };
}

fn with_state(f: impl FnOnce(&Shared)) {
    let s = STATE.with(|s| s.borrow().clone());
    if let Some(s) = s {
        f(&s);
    }
}

/// The dialog runs on its own thread so the window keeps drawing. Only one is open at a time.
fn pick_file(weak: &Weak<App>, what: &'static str, kinds: &'static [&'static str], then: impl FnOnce(&App, PathBuf) + Send + 'static) {
    if DIALOG.swap(true, Ordering::SeqCst) {
        return;
    }
    let weak = weak.clone();
    std::thread::spawn(move || {
        let got = rfd::FileDialog::new().add_filter(what, kinds).pick_file();
        DIALOG.store(false, Ordering::SeqCst);
        if let Some(path) = got {
            // The window goes on working while the dialog is open. Away from the first page, the choice of firmware is made.
            let _ = weak.upgrade_in_event_loop(move |ui| {
                if ui.get_page() == 0 {
                    then(&ui, path);
                }
            });
        }
    });
}

fn open_patch(ui: &App, state: &Shared, path: &Path) {
    match Patch::from_path(path) {
        Ok(p) => {
            ui.set_file_name(p.label().into());
            {
                let mut s = state.borrow_mut();
                s.file = Some(p);
                s.choice = 2;
            }
            forget_check(ui);
            rebuild(ui, state);
        }
        Err(e) => ui.set_image_error(e.into()),
    }
}

fn accept_stock(ui: &App, state: &Shared, stock: Stock, path: &Path) {
    finder::keep(&stock);
    let name = path.file_name().unwrap_or_default().to_string_lossy().to_string();
    ui.set_stock_note(format!("Retevis's stock file is here and checked ({name}).").into());
    ui.set_stock_error("".into());
    ui.set_stock_ok(true);
    state.borrow_mut().stock = Some(stock);
}

/// Where Retevis offers LCD V1.41. The app itself downloads nothing.
const DOWNLOADS: &str = "https://ph.retevis.com/pages/download-software";

fn open_page(address: &str) {
    let _ = if cfg!(windows) {
        std::process::Command::new("rundll32.exe").args(["url.dll,FileProtocolHandler", address]).spawn()
    } else {
        std::process::Command::new("xdg-open").arg(address).spawn()
    };
}

/// Makes the image for what is chosen now. Without a checked image, the app can't go on.
fn rebuild(ui: &App, state: &Shared) {
    let mut s = state.borrow_mut();
    let patch: Result<Option<Patch>, String> = match s.choice {
        0 => s.choices.look.patch().map(Some).ok_or_else(|| "This animation and this sound don't go together. Choose another sound.".to_string()),
        2 => Ok(s.file.clone()),
        _ => Ok(None),
    };
    let name = match (s.choice, &patch) {
        (0, _) => s.built_in.label(),
        (_, Ok(Some(p))) => p.label(),
        _ => Stock::LABEL.to_string(),
    };
    let image = s.stock.as_ref().map(|st| match patch {
        Ok(Some(p)) => Image::patched(st, &p),
        Ok(None) => Image::stock(st),
        Err(e) => Err(e),
    });
    ui.set_choice(s.choice);
    ui.set_image_name(name.into());
    let (image, error) = match image {
        None => (None, String::new()),
        Some(Ok(i)) => (Some(i), String::new()),
        Some(Err(e)) => (None, e),
    };
    ui.set_image_error(error.into());
    ui.set_image_ok(image.is_some());
    ui.set_blocks(image.as_ref().map_or(0, |i| i.block_count() as i32));
    let print: String = image.as_ref().map_or(String::new(), |i| i.sha256().chars().take(12).collect());
    ui.set_print(print.into());
    s.image = image;
}

/// What was found out about one radio doesn't hold for another one, or for other choices.
fn forget_check(ui: &App) {
    ui.set_checked(false);
    ui.set_check_note("".into());
    ui.set_check_error("".into());
    ui.set_sound_note("".into());
    ui.set_sound_error("".into());
}

fn use_port(ui: &App, s: &mut State, port: Option<String>) {
    if s.port != port {
        s.port = port;
        forget_check(ui);
    }
}

fn list_cables(ui: &App, state: &Shared) {
    let mut s = state.borrow_mut();
    let now = port::cables();
    let place = |p: &Option<String>| p.as_ref().and_then(|p| now.iter().position(|c| &c.port == p));
    let index = place(&s.port).or_else(|| port::obvious(&now));
    if let Some(i) = index {
        use_port(ui, &mut s, Some(now[i].port.clone()));
    }
    if now != s.cables {
        let rows: Vec<CableRow> = now.iter().map(|c| CableRow { port: c.port.as_str().into(), what: c.what.as_str().into() }).collect();
        ui.set_cables(ModelRc::new(VecModel::from(rows)));
        s.cables = now;
    }
    let index = index.map_or(-1, |i| i as i32);
    if ui.get_cable() != index {
        ui.set_cable(index);
    }
}

fn chosen_port(ui: &App, state: &Shared) -> Option<String> {
    let s = state.borrow();
    usize::try_from(ui.get_cable()).ok().and_then(|i| s.cables.get(i)).map(|c| c.port.clone())
}

/// The rows of a list, each with whether it can be chosen.
fn list<'a>(rows: impl Iterator<Item = (&'a str, bool)>) -> ModelRc<Choice> {
    ModelRc::new(VecModel::from(rows.map(|(name, on)| Choice { name: name.into(), on }).collect::<Vec<_>>()))
}

/// The page "Look and sound". Each pick changes the choices, is remembered, and plays.
fn wire_up_look(ui: &App, state: &Shared) {
    let pick = |change: fn(&mut Choices, i32), sound: bool, plays: bool| {
        let (weak, state) = (ui.as_weak(), state.clone());
        move |i: i32| {
            let Some(ui) = weak.upgrade() else { return };
            let (old, mut new) = { let c = state.borrow().choices; (c, c) };
            change(&mut new, i);
            let mut fell_back = false;
            if !new.look.allowed() {
                fell_back = new.sounds.boot;
                new.look.tune = 0;
            }
            state.borrow_mut().choices = new;
            show_choices(&ui, &new, fell_back);
            if new != old {
                choices::save(&new);
                if (new.sounds, new.keep_keys, new.keep_volume) != (old.sounds, old.keep_keys, old.keep_volume) {
                    forget_check(&ui);
                }
                if new.look != old.look {
                    rebuild(&ui, &state);
                }
            }
            if plays {
                preview(&ui, &state, sound);
            }
        }
    };
    ui.on_pick_scene(pick(|c, i| c.look.scene = i as u8, true, true));
    ui.on_pick_tune(pick(
        |c, i| {
            c.sounds.boot = (i as usize) < TUNES.len();
            if c.sounds.boot {
                c.look.tune = i as u8;
            }
        },
        true,
        true,
    ));
    ui.on_pick_pcview(pick(|c, i| c.look.pc = i as u8 + 1, true, true));
    ui.on_pick_transfer(pick(|c, i| c.sounds.transfer = i as u8, true, true));
    ui.on_pick_volume(pick(|c, i| (c.keep_volume, c.sounds.volume) = (!c.keep_volume && c.sounds.volume == i as u8, i as u8), false, false));
    ui.on_pick_keys({
        let pick = pick(|c, i| (c.keep_keys, c.sounds.keys) = (!c.keep_keys && c.sounds.keys == (i == 1), i == 1), false, false);
        move |on| pick(i32::from(on))
    });
    ui.on_pick_tab({
        let (weak, state) = (ui.as_weak(), state.clone());
        move |i| {
            let Some(ui) = weak.upgrade() else { return };
            if ui.get_tab() != i {
                ui.set_tab(i);
                show_choices(&ui, &state.borrow().choices, false);
                preview(&ui, &state, false);
            }
        }
    });
    ui.on_play({
        let (weak, state) = (ui.as_weak(), state.clone());
        move || {
            if let Some(ui) = weak.upgrade() {
                preview(&ui, &state, true);
            }
        }
    });
    ui.on_flip_mute({
        let (weak, state) = (ui.as_weak(), state.clone());
        move || {
            let Some(ui) = weak.upgrade() else { return };
            let mut s = state.borrow_mut();
            s.choices.mute = !s.choices.mute;
            ui.set_mute(s.choices.mute);
            if s.choices.mute {
                rt95flash::sound::stop();
            }
            choices::save(&s.choices);
        }
    });
}

/// Puts the choices in the window. `fell_back`: the sound was changed because it doesn't go with the new animation.
fn show_choices(ui: &App, c: &Choices, fell_back: bool) {
    let each = |tune: u8| Look { tune, ..c.look }.allowed();
    let tunes = ui.get_tunes();
    if tunes.row_count() == 0 {
        ui.set_tunes(list(TUNES.iter().enumerate().map(|(i, n)| (*n, each(i as u8))).chain([("Off", true)])));
    } else {
        // A new list would take the keyboard's place in it away, so only what changed is changed.
        for i in 0..TUNES.len() {
            if let Some(row) = tunes.row_data(i)
                && row.on != each(i as u8)
            {
                tunes.set_row_data(i, Choice { on: !row.on, ..row });
            }
        }
    }
    ui.set_scene(c.look.scene.into());
    ui.set_tune(if c.sounds.boot { c.look.tune.into() } else { TUNES.len() as i32 });
    ui.set_pcview(i32::from(c.look.pc) - 1);
    ui.set_transfer(c.sounds.transfer.into());
    ui.set_keys(c.sounds.keys);
    ui.set_volume(if c.keep_volume { -1 } else { c.sounds.volume.into() });
    ui.set_keep_keys(c.keep_keys);
    ui.set_mute(c.mute);
    let why = format!("\"{}\" only goes with animations that light up the letters one by one: 01, 05, 06, 09 and 10.", TUNES[3]);
    ui.set_tune_note(match (each(3), fell_back) {
        (true, _) => "".into(),
        (false, true) => format!("{why} The sound is now \"{}\".", TUNES[0]).into(),
        (false, false) => why.into(),
    });
    let (name, about) = if ui.get_tab() == 0 { SCENES[usize::from(c.look.scene)] } else { PCVIEWS[usize::from(c.look.pc) - 1] };
    let off = if ui.get_tab() == 0 { !c.sounds.boot } else { TRANSFERS.get(usize::from(c.sounds.transfer)) == Some(&"Off") };
    ui.set_silent(if off { "No sound, because it is set to Off." } else if c.sounds.volume == 0 && !c.keep_volume { "No sound, because the volume is 0." } else { "" }.into());
    ui.set_now_name(name.into());
    ui.set_now_about(about.into());
}

/// Plays what is chosen, with its sound unless that is off on the radio or muted here.
fn preview(ui: &App, state: &Shared, sound: bool) {
    let c = state.borrow().choices;
    let sound = sound && !c.mute && (c.keep_volume || c.sounds.volume > 0);
    player::play(if ui.get_tab() == 0 || ui.get_page() != LOOK {
        Wish::StartUp { scene: c.look.scene, tune: (sound && c.sounds.boot).then_some(c.look.tune) }
    } else {
        Wish::Computer { pc: c.look.pc, sound: sound.then_some(c.sounds.transfer) }
    });
}

/// Start-up sound, transfer sound, key beeps, volume.
fn in_words(s: &Sounds) -> [String; 4] {
    let on = |b: bool| if b { "On" } else { "Off" }.to_string();
    let volume = if s.volume == 0 { "0, so all of these are silent".into() } else { format!("{} of 5", s.volume) };
    [on(s.boot), TRANSFERS[usize::from(s.transfer).min(TRANSFERS.len() - 1)].to_string(), on(s.keys), volume]
}

struct Checked {
    model: Result<String, String>,
    /// None when they were not asked for.
    sounds: Option<Result<String, String>>,
    /// The settings that the radio has now.
    now: Option<Sounds>,
}

/// Reads the model, and when `want` is given, sees to it that the radio has those sound settings.
fn check(port: &str, want: Option<Choices>) -> Checked {
    let mut wire = match Port::open(port, link::NORMAL_BAUD) {
        Ok(p) => p,
        Err(e) => return Checked { model: Err(e), sounds: None, now: None },
    };
    let Some(want) = want else {
        return Checked { model: link::check_radio(&mut wire, Times::default()).map_err(|f| check_advice(&f)), sounds: None, now: None };
    };
    let (model, had) = match settings::read(&mut wire, Times::default()) {
        Ok(r) => r,
        Err(f) => return Checked { model: Err(check_advice(&f)), sounds: None, now: None },
    };
    let kept = want;
    let mut want = kept.sounds;
    if kept.keep_keys {
        want.keys = had.keys;
    }
    if kept.keep_volume {
        want.volume = had.volume;
    }
    let [boot, transfer, keys, _] = in_words(&want);
    let all = format!("start-up sound {}, transfer sound {transfer}, key beeps {}, volume {}", boot.to_lowercase(), keys.to_lowercase(), want.volume);
    let silent = match (want.volume, kept.keep_volume) {
        (0, true) => " The radio's volume is 0, so all of these are silent. To hear them, go back and pick a volume.",
        (0, false) => " At volume 0 all of these are silent.",
        _ => "",
    };
    let sounds: Result<String, String> = if had == want {
        Ok(format!("The radio already has your choices: {all}.{silent}"))
    } else {
        settings::save(&mut wire, Times::default(), want)
            .map(|_| match (had.volume, want.volume) {
                (0, 1..) => format!("Saved: {all}. The sounds were silent because the volume was 0. It is now set to {}.", want.volume),
                _ => format!("Saved: {all}.{silent}"),
            })
            .map_err(|f| format!("The app can't tell if the sounds were saved. {}", check_advice(&f)))
    };
    let now = sounds.is_ok().then_some(want);
    Checked { model: Ok(model), sounds: Some(sounds), now }
}

/// A sheet of small dots, `w` x `h` of the window's units, sharp at any scale.
fn dots(scale: f32, w: i32, h: i32) -> Picture {
    let px = |v: f32| (v * scale).round().max(1.0) as u32;
    let (step, dot) = (px(8.0), px(1.4));
    let (w, h) = (px(w as f32), px(h as f32));
    let mut b = SharedPixelBuffer::<Rgba8Pixel>::new(w, h);
    for (i, p) in b.make_mut_slice().iter_mut().enumerate() {
        let (x, y) = (i as u32 % w, i as u32 / w);
        let on = x % step < dot && y % step < dot;
        *p = if on { Rgba8Pixel { r: 0xa8, g: 0xab, b: 0xad, a: 255 } } else { Rgba8Pixel { r: 0, g: 0, b: 0, a: 0 } };
    }
    Picture::from_rgba8(b)
}

fn start_writing(ui: &App, port: String, image: Image) {
    WRITING.store(true, Ordering::SeqCst);
    ui.set_hold_on(false);
    ui.set_done(0);
    ui.set_total(image.block_count() as i32);
    ui.set_page(WRITE);
    let weak = ui.as_weak();
    std::thread::spawn(move || {
        let _awake = Awake::new();
        let began = Instant::now();
        note(&format!("writing {} to {port}, sha256 {}", image.label(), image.sha256()));
        // Even a crash in here must end with a message and a window that can be closed.
        let r = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| match Port::open(&port, link::UPDATE_BAUD) {
            Err(e) => Err(Stopped { fault: Fault::Port(e), written: false }),
            Ok(mut p) => link::flash(&mut p, &image, Times::default(), &mut |done, _| {
                let _ = weak.upgrade_in_event_loop(move |ui| ui.set_done(done as i32));
            }),
        }))
        .unwrap_or_else(|_| Err(Stopped { fault: Fault::Strange("the app had a problem".into()), written: true }));
        match &r {
            Ok(()) => note(&format!("done: {} blocks in {:.1} s", image.block_count(), began.elapsed().as_secs_f32())),
            Err(s) => note(&format!("stopped ({}): {}", if s.written { "part way" } else { "nothing written" }, s.fault)),
        }
        WRITING.store(false, Ordering::SeqCst);
        let _ = weak.upgrade_in_event_loop(move |ui| {
            ui.set_good(r.is_ok());
            if let Err(s) = r {
                ui.set_written(s.written);
                ui.set_trouble(plain(&s.fault).into());
                ui.set_advice(flash_advice(&s.fault));
            } else if ui.get_choice() == 0 {
                ui.set_tab(0);
                with_state(|s| {
                    show_choices(&ui, &s.borrow().choices, false);
                    preview(&ui, s, false);
                });
            }
            ui.set_page(RESULT);
        });
    });
}

fn plain(f: &Fault) -> String {
    match f {
        // Opening the port already gives a full sentence.
        Fault::Port(s) if s.ends_with('.') => s.clone(),
        f => f.to_string(),
    }
}

fn check_advice(f: &Fault) -> String {
    match f {
        Fault::Silent => "The radio didn't answer. Is it on, with the cable pushed in all the way? If another program just used it, unplug the radio's power for a moment and try again. If the radio doesn't start any more, press Skip.".into(),
        Fault::Port(_) => format!("{} Unplug the cable, plug it back in and try again.", plain(f)),
        f => f.to_string(),
    }
}

fn flash_advice(f: &Fault) -> SharedString {
    match f {
        Fault::Silent => "It may not be in update mode. Unplug the power, hold P1 and the knob, plug the power back in, and check that the screen stays dark. Also push the cable in all the way.",
        Fault::NormalMode => "Unplug the power, hold P1 and the knob, and plug the power back in while still holding both.",
        Fault::BadEcho | Fault::Port(_) => "Unplug the cable, push it back in firmly at both ends, and put the radio in update mode again.",
        Fault::Refused { .. } => "Check that the cable is pushed in all the way and the power is steady, then put the radio in update mode again.",
        Fault::Strange(_) | Fault::WrongRadio(_) => "Unplug the power and put the radio in update mode again.",
    }
    .into()
}

/// One line for each thing done, in `log.txt` next to the kept stock file.
fn note(what: &str) {
    use std::io::Write;
    let Some(dir) = finder::app_folder() else { return };
    let _ = std::fs::create_dir_all(&dir);
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(dir.join("log.txt")) {
        let _ = writeln!(f, "{}  {what}", utc());
    }
}

/// "2026-12-25 20:41:03 UTC"
fn utc() -> String {
    let s = SystemTime::now().duration_since(SystemTime::UNIX_EPOCH).map_or(0, |d| d.as_secs());
    let (days, t) = ((s / 86_400) as i64 + 719_468, s % 86_400);
    let era = days.div_euclid(146_097);
    let doe = days.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let (d, m) = (doy - (153 * mp + 2) / 5 + 1, if mp < 10 { mp + 3 } else { mp - 9 });
    let y = yoe + era * 400 + i64::from(m <= 2);
    format!("{y:04}-{m:02}-{d:02} {:02}:{:02}:{:02} UTC", t / 3600, t / 60 % 60, t % 60)
}

/// Keeps the computer from going to sleep while it exists.
struct Awake;

impl Awake {
    fn new() -> Awake {
        #[cfg(windows)]
        unsafe {
            use windows_sys::Win32::System::Power::*;
            SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED);
        }
        Awake
    }
}

impl Drop for Awake {
    fn drop(&mut self) {
        #[cfg(windows)]
        unsafe {
            use windows_sys::Win32::System::Power::*;
            SetThreadExecutionState(ES_CONTINUOUS);
        }
    }
}
