//! The O2 editor: a native Vulkan viewport in a workspace of React and TypeScript panels, in Tauri.
//!
//! Tauri (Tao and Wry) owns the top-level window and the webview, and React the layout. A render thread
//! owns the viewport's child window, its Vulkan objects, the scene and the viewport's input. The panels
//! reach the scene only through Tauri commands that send it messages; a command answers only whether it
//! refused its arguments or could not reach the render thread, and what the scene holds comes back only in
//! the events the render thread emits. With `--standalone` the same viewport runs in a top-level window on
//! the main thread, with no Tauri, for comparison. Design: `docs/design/editor.md`.

mod gpu;
mod input;
mod scene;
mod stats;
mod viewport;
mod win32;

use std::process::ExitCode;
use std::sync::mpsc::{self, Sender};
use std::thread::{self, JoinHandle};

use tauri::{AppHandle, Emitter, Manager, RunEvent, State, WindowEvent};
use winit::raw_window_handle::Win32WindowHandle;

use crate::gpu::{Options, PresentMode};
use crate::scene::{Edit, EditNumber, Extent, Field, ObjectId, Outline, PixelRect, SelectionStep};
use crate::viewport::{Host, Message, NoPanels, Panels, Undelivered};

const USAGE: &str =
    "usage: o2-editor [--standalone] [--size WxH] [--present fifo|mailbox|immediate] [--validate]";
/// The label `tauri.conf.json` gives the main window, and its webview.
const MAIN: &str = "main";
/// The standalone window's size where `--size` is not given, in physical pixels.
const STANDALONE_SIZE: Extent = Extent {
    width: 1280,
    height: 720,
};

/// The command line.
#[derive(Debug, PartialEq, Eq)]
struct Args {
    /// `Some` for a standalone run, with its window's size; `None` for the editor.
    standalone: Option<Extent>,
    options: Options,
}

/// Reads the command line, without the program's name.
fn parse(mut words: impl Iterator<Item = String>) -> Result<Args, String> {
    let mut standalone = false;
    let mut size = None;
    let mut options = Options {
        present: PresentMode::Fifo,
        validate: false,
    };
    while let Some(word) = words.next() {
        match word.as_str() {
            "--standalone" => standalone = true,
            "--validate" => options.validate = true,
            "--size" => {
                let value = words.next().ok_or("--size needs a value, WxH")?;
                size = Some(
                    parse_size(&value)
                        .ok_or_else(|| format!("--size {value}: not WxH with both above 0"))?,
                );
            }
            "--present" => {
                let value = words.next().ok_or("--present needs a value")?;
                options.present = PresentMode::parse(&value)
                    .ok_or_else(|| format!("--present {value}: not a mode"))?;
            }
            other => return Err(format!("{other}: not an argument")),
        }
    }
    match (standalone, size) {
        (true, size) => Ok(Args {
            standalone: Some(size.unwrap_or(STANDALONE_SIZE)),
            options,
        }),
        (false, None) => Ok(Args {
            standalone: None,
            options,
        }),
        (false, Some(_)) => Err(
            "--size is for --standalone: in the editor, the layout sizes the viewport".to_owned(),
        ),
    }
}

fn parse_size(value: &str) -> Option<Extent> {
    let (width, height) = value.split_once('x')?;
    let extent = Extent {
        width: width.parse().ok()?,
        height: height.parse().ok()?,
    };
    (extent.width > 0 && extent.height > 0).then_some(extent)
}

fn main() -> ExitCode {
    let args = match parse(std::env::args().skip(1)) {
        Ok(args) => args,
        Err(error) => {
            stats::complain(format_args!("{error}\n{USAGE}"));
            return ExitCode::from(2);
        }
    };
    match args.standalone {
        Some(size) => {
            match viewport::run(Host::Standalone { size }, args.options, Box::new(NoPanels)) {
                Ok(()) => ExitCode::SUCCESS,
                Err(error) => {
                    stats::complain(format_args!("viewport: {error}"));
                    ExitCode::FAILURE
                }
            }
        }
        None => editor(args.options),
    }
}

/// The render thread's inbox, in Tauri's managed state.
struct Inbox(Sender<Message>);

impl Inbox {
    fn send(&self, message: Message) -> Result<(), String> {
        self.0
            .send(message)
            .map_err(|error| format!("the viewport has stopped: {error}"))
    }
}

/// Selects object `id`, or nothing for `null`.
#[tauri::command]
fn select(inbox: State<'_, Inbox>, id: Option<ObjectId>) -> Result<(), String> {
    inbox.send(Message::Select(id))
}

/// Moves the selection one object along scene order: `step` is -1 for the previous, +1 for the next.
#[tauri::command]
fn move_selection(inbox: State<'_, Inbox>, step: i32) -> Result<(), String> {
    let step = SelectionStep::from_offset(step).ok_or("the step must be -1 or 1")?;
    inbox.send(Message::MoveSelection(step))
}

/// Sets one authored field of object `id`: its centre's `x` or `y`, its `width` or `height` in world units,
/// or its `hue` in degrees. `number` is the edit's number, which the outline carries once the edit is
/// applied. An unknown field is refused as Tauri reads the arguments.
#[tauri::command]
fn set_field(
    inbox: State<'_, Inbox>,
    id: ObjectId,
    field: Field,
    value: f32,
    number: EditNumber,
) -> Result<(), String> {
    let edit = Edit::new(field, value).map_err(|error| error.to_string())?;
    inbox.send(Message::Edit(id, edit, number))
}

/// Asks the render thread for the scene's outline and whether the viewport has the keyboard, which come back
/// as a `scene` event and a `viewport-focus` event.
#[tauri::command]
fn request_scene(inbox: State<'_, Inbox>) -> Result<(), String> {
    inbox.send(Message::RequestScene)
}

/// Turns the scripted motion on where it is off and off where it is on; the scene's outline, with its new
/// state, comes back as a `scene` event.
#[tauri::command]
fn toggle_animate(inbox: State<'_, Inbox>) -> Result<(), String> {
    inbox.send(Message::ToggleAnimate)
}

/// Places the viewport over this rectangle of the main window's client area, in physical pixels.
#[tauri::command]
fn set_viewport_rect(
    inbox: State<'_, Inbox>,
    x: i32,
    y: i32,
    width: u32,
    height: u32,
) -> Result<(), String> {
    inbox.send(Message::Place(PixelRect {
        x,
        y,
        width,
        height,
    }))
}

/// The editor's panels, reached through Tauri from the render thread: each notice is emitted from the app to
/// every listener of its name, and the main webview is asked to take the keyboard. A failed notice is
/// returned, for the viewport to send again; a failed hand-over is reported on stderr here and returned, for
/// the viewport to take the keyboard back.
struct TauriPanels(AppHandle);

impl TauriPanels {
    fn emit(&self, event: &str, payload: impl serde::Serialize + Clone) -> Result<(), Undelivered> {
        self.0
            .emit(event, payload)
            .map_err(|error| Undelivered(format!("emitting {event}: {error}")))
    }
}

impl Panels for TauriPanels {
    fn scene(&mut self, outline: &Outline) -> Result<(), Undelivered> {
        self.emit("scene", outline)
    }

    fn viewport_focus(&mut self, has_keyboard: bool) -> Result<(), Undelivered> {
        self.emit("viewport-focus", has_keyboard)
    }

    fn takes_keyboard(&self) -> bool {
        true
    }

    fn take_keyboard(&mut self) -> bool {
        let Some(window) = self.0.get_webview_window(MAIN) else {
            stats::complain(format_args!(
                "handing the panels the keyboard: no main window"
            ));
            return false;
        };
        let webview: &tauri::Webview = window.as_ref();
        match webview.set_focus() {
            Ok(()) => true,
            Err(error) => {
                stats::complain(format_args!("handing the panels the keyboard: {error}"));
                false
            }
        }
    }
}

/// Runs the viewport for the editor, then ends the app with its outcome. The child window is dropped
/// before `exit` is asked for, while the main thread still pumps the messages its destruction sends.
fn render_thread(
    parent: Win32WindowHandle,
    inbox: mpsc::Receiver<Message>,
    options: Options,
    app: &AppHandle,
) {
    let panels = Box::new(TauriPanels(app.clone()));
    let code = match viewport::run(Host::Editor { parent, inbox }, options, panels) {
        Ok(()) => 0,
        Err(error) => {
            stats::complain(format_args!("viewport: {error}"));
            1
        }
    };
    app.exit(code);
}

/// The app's context, built from `tauri.conf.json` at compile time.
#[expect(
    clippy::disallowed_types,
    reason = "the macro's output names std's HashMap for Tauri's own config tables; the scene never walks them"
)]
fn context() -> tauri::Context {
    tauri::generate_context!()
}

/// Runs the editor: Tauri on this thread, the viewport on a render thread started once the main window
/// exists. This thread never waits on the render thread while that thread's child window exists: making and
/// destroying it sends messages this thread must pump.
fn editor(options: Options) -> ExitCode {
    let (started, start) = mpsc::channel::<JoinHandle<()>>();
    let built = tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            select,
            move_selection,
            set_field,
            toggle_animate,
            set_viewport_rect,
            request_scene
        ])
        .setup(move |app| {
            let window = app
                .get_webview_window(MAIN)
                .ok_or("tauri.conf.json makes no window labelled main")?;
            let parent = win32::handle_of(&window)?;
            let (inbox, messages) = mpsc::channel();
            app.manage(Inbox(inbox));
            let handle = app.handle().clone();
            let thread = thread::Builder::new()
                .name("viewport".to_owned())
                .spawn(move || render_thread(parent, messages, options, &handle))?;
            started.send(thread)?;
            Ok(())
        })
        .build(context());
    let app = match built {
        Ok(app) => app,
        Err(error) => {
            stats::complain(format_args!("the editor could not start: {error}"));
            return ExitCode::FAILURE;
        }
    };

    let mut render: Option<JoinHandle<()>> = None;
    let mut quit_sent = false;
    app.run(move |app, event| {
        if render.is_none() {
            render = start.try_recv().ok();
        }
        match event {
            // The close waits for the render thread to drop the child; a thread that has already ended,
            // or never started, holds nothing up.
            RunEvent::WindowEvent {
                event: WindowEvent::CloseRequested { api, .. },
                ..
            } => {
                let running = render.as_ref().is_some_and(|thread| !thread.is_finished());
                let told = quit_sent
                    || app
                        .try_state::<Inbox>()
                        .is_some_and(|inbox| inbox.send(Message::Quit).is_ok());
                if running && told {
                    quit_sent = true;
                    api.prevent_close();
                }
            }
            RunEvent::Exit => {
                if let Some(thread) = render.take()
                    && thread.join().is_err()
                {
                    stats::complain(format_args!("the render thread panicked"));
                }
            }
            _ => {}
        }
    });
    ExitCode::SUCCESS
}

#[cfg(test)]
mod tests {
    use super::{Args, STANDALONE_SIZE, parse};
    use crate::gpu::{Options, PresentMode};
    use crate::scene::Extent;

    fn args(line: &str) -> Result<Args, String> {
        parse(line.split_whitespace().map(str::to_owned))
    }

    #[test]
    fn no_arguments_run_the_editor_with_fifo() {
        let expected = Args {
            standalone: None,
            options: Options {
                present: PresentMode::Fifo,
                validate: false,
            },
        };
        assert_eq!(args(""), Ok(expected));
    }

    #[test]
    fn every_argument_is_read() {
        let parsed = args("--standalone --size 1920x1080 --present immediate --validate").unwrap();
        assert_eq!(
            parsed.standalone,
            Some(Extent {
                width: 1920,
                height: 1080
            })
        );
        assert_eq!(
            parsed.options,
            Options {
                present: PresentMode::Immediate,
                validate: true
            }
        );
    }

    #[test]
    fn standalone_without_a_size_takes_the_default() {
        assert_eq!(
            args("--standalone").unwrap().standalone,
            Some(STANDALONE_SIZE)
        );
    }

    #[test]
    fn bad_arguments_are_refused() {
        for line in [
            "--size 800x600",
            "--standalone --size 800",
            "--standalone --size 0x600",
            "--standalone --size",
            "--present vsync",
            "--present",
            "--fullscreen",
        ] {
            assert!(args(line).is_err(), "{line}");
        }
    }
}
