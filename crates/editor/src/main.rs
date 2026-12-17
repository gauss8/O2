//! The O2 editor spike: a native Vulkan viewport beside a React and TypeScript inspector, in Tauri.
//!
//! Tauri (Tao and Wry) owns the top-level window and the webview, and React the layout. A render thread
//! owns the viewport's child window, its Vulkan objects, the scene and the viewport's input; the inspector
//! reaches the scene only through Tauri commands that send it messages. With `--standalone` the same
//! viewport runs in a top-level window on the main thread, with no Tauri, for comparison. Design:
//! `docs/design/editor.md`.

mod gpu;
mod scene;
mod stats;
mod viewport;
mod win32;

use std::process::ExitCode;
use std::sync::mpsc::{self, Sender};
use std::thread::{self, JoinHandle};

use tauri::{AppHandle, Manager, RunEvent, State, WindowEvent};
use winit::raw_window_handle::Win32WindowHandle;

use crate::gpu::{Options, PresentMode};
use crate::scene::{Extent, PixelRect, Square, World};
use crate::viewport::{Host, Message};

const USAGE: &str =
    "usage: o2-editor [--standalone] [--size WxH] [--present fifo|mailbox|immediate] [--validate]";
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
        Some(size) => match viewport::run(Host::Standalone { size }, args.options) {
            Ok(()) => ExitCode::SUCCESS,
            Err(error) => {
                stats::complain(format_args!("viewport: {error}"));
                ExitCode::FAILURE
            }
        },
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

/// Replaces the authored square: centre `x`, `y` and side `size` in world units, `hue` in degrees.
#[tauri::command]
fn set_object(inbox: State<'_, Inbox>, x: f32, y: f32, size: f32, hue: f32) -> Result<(), String> {
    let square = Square::new(World { x, y }, size, hue).ok_or("the size must be at least 0.01")?;
    inbox.send(Message::SetSquare(square))
}

/// Turns the scripted motion on or off.
#[tauri::command]
fn set_animate(inbox: State<'_, Inbox>, animate: bool) -> Result<(), String> {
    inbox.send(Message::SetAnimate(animate))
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

/// Runs the viewport for the editor, then ends the app with its outcome. The child window is dropped
/// before `exit` is asked for, while the main thread still pumps the messages its destruction sends.
fn render_thread(
    parent: Win32WindowHandle,
    inbox: mpsc::Receiver<Message>,
    options: Options,
    app: &AppHandle,
) {
    let code = match viewport::run(Host::Editor { parent, inbox }, options) {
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
            set_object,
            set_animate,
            set_viewport_rect
        ])
        .setup(move |app| {
            let window = app
                .get_webview_window("main")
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
