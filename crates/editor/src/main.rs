//! The O2 editor: a native Vulkan viewport in a workspace of React and TypeScript panels, in Tauri.
//!
//! Tauri (Tao and Wry) owns the top-level window and the webview, and React the layout. A render thread
//! owns the viewport's child window, its Vulkan objects, the scene and the viewport's input. The panels
//! reach the scene only through Tauri commands that send it messages; a command answers only whether it
//! refused its arguments or could not reach the render thread, and what the scene holds comes back only in
//! the events the render thread emits. With `--standalone` the same viewport runs in a top-level window on
//! the main thread, with no Tauri, for comparison. Design: `docs/design/editor.md`.

mod input;
mod scene;
mod stats;
mod viewport;

use std::io::{self, Write};
use std::process::ExitCode;
use std::sync::mpsc::{self, Sender};
use std::thread::{self, JoinHandle};

use o2_engine::ObjectId;
use o2_gpu::{GpuOptions, PresentMode};
use o2_platform::Parent;
use o2_renderer::{Extent, PixelRect};
use tauri::{AppHandle, Emitter, Manager, RunEvent, State, WindowEvent};

use crate::scene::{Change, Edit, EditNumber, Field, Kind, Outline, Start, Toward};
use crate::viewport::{Host, Message, NoPanels, Panels, Request, Undelivered};

const USAGE: &str = "\
usage: o2-editor [--standalone] [--size WxH] [--present fifo|mailbox|immediate] [--validate] [--empty]
       o2-editor --version";
/// The label `tauri.conf.json` gives the main window, and its webview.
const MAIN: &str = "main";
/// The standalone window's size where `--size` is not given, in physical pixels.
const STANDALONE_SIZE: Extent = Extent {
    width: 1280,
    height: 720,
};

/// What the command line asks for.
#[derive(Debug, PartialEq, Eq)]
enum Command {
    /// `--version`, alone: write the build version and open nothing.
    Version,
    /// Run the editor or the standalone window.
    Run(Args),
}

/// The command line of a run.
#[derive(Debug, PartialEq, Eq)]
struct Args {
    /// `Some` for a standalone run, with its window's size; `None` for the editor.
    standalone: Option<Extent>,
    options: GpuOptions,
    /// What the scene starts with: Tower fall, or no object for `--empty`.
    start: Start,
}

/// Reads the command line, without the program's name.
fn parse(words: impl Iterator<Item = String>) -> Result<Command, String> {
    let words: Vec<String> = words.collect();
    if words.iter().any(|word| word == "--version") {
        return if words.len() == 1 {
            Ok(Command::Version)
        } else {
            Err("--version takes no other argument".to_owned())
        };
    }
    parse_run(words.into_iter()).map(Command::Run)
}

/// Reads the command line of a run.
fn parse_run(mut words: impl Iterator<Item = String>) -> Result<Args, String> {
    let mut standalone = false;
    let mut size = None;
    let mut start = Start::TowerFall;
    let mut options = GpuOptions {
        present: PresentMode::Fifo,
        validate: false,
    };
    while let Some(word) = words.next() {
        match word.as_str() {
            "--standalone" => standalone = true,
            "--validate" => options.validate = true,
            "--empty" => start = Start::Empty,
            "--size" => {
                let value = words.next().ok_or("--size needs a value, WxH")?;
                size = Some(
                    parse_size(&value)
                        .ok_or_else(|| format!("--size {value}: not WxH with both above 0"))?,
                );
            }
            "--present" => {
                let value = words.next().ok_or("--present needs a value")?;
                options.present =
                    present_mode(&value).ok_or_else(|| format!("--present {value}: not a mode"))?;
            }
            other => return Err(format!("{other}: not an argument")),
        }
    }
    match (standalone, size) {
        (true, size) => Ok(Args {
            standalone: Some(size.unwrap_or(STANDALONE_SIZE)),
            options,
            start,
        }),
        (false, None) => Ok(Args {
            standalone: None,
            options,
            start,
        }),
        (false, Some(_)) => Err(
            "--size is for --standalone: in the editor, the layout sizes the viewport".to_owned(),
        ),
    }
}

/// The present mode a command-line word names.
fn present_mode(word: &str) -> Option<PresentMode> {
    [
        PresentMode::Fifo,
        PresentMode::Mailbox,
        PresentMode::Immediate,
    ]
    .into_iter()
    .find(|mode| mode.name() == word)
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
        Ok(Command::Version) => return write_version(),
        Ok(Command::Run(args)) => args,
        Err(error) => {
            stats::complain(format_args!("{error}\n{USAGE}"));
            return ExitCode::from(2);
        }
    };
    stats::say(format_args!("{}", start_line()));
    match args.standalone {
        Some(size) => {
            let host = Host::Standalone { size };
            match viewport::run(host, args.options, args.start, Box::new(NoPanels)) {
                Ok(()) => ExitCode::SUCCESS,
                Err(error) => {
                    stats::complain(format_args!("viewport: {error}"));
                    ExitCode::FAILURE
                }
            }
        }
        None => editor(args.options, args.start),
    }
}

/// The line the editor writes to stdout as it starts, before it opens a window: the build version, the one
/// `--version` writes.
fn start_line() -> String {
    format!("version: {}", o2_build_info::build_version())
}

/// Writes the line `--version` asks for to stdout. A write stdout refuses is a failure the exit code
/// reports, with a line on stderr, and not a panic.
fn write_version() -> ExitCode {
    let mut out = io::stdout().lock();
    match writeln!(out, "o2-editor {}", o2_build_info::build_version()).and_then(|()| out.flush()) {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            // The exit code reports the failure even when stderr cannot take the line.
            writeln!(
                io::stderr().lock(),
                "o2-editor: cannot write to stdout: {error}"
            )
            .ok();
            ExitCode::FAILURE
        }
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

    /// Sends one numbered change, of the authored state or the selection. The scene makes it once, and the
    /// outline that answers it carries the last number the scene noted: `number` where the change is made
    /// or refused.
    fn change(&self, change: Change, number: EditNumber) -> Result<(), String> {
        self.send(Message::Scene(Request::Change(change, number)))
    }

    /// Sends the edit that `text`, as typed into `field` of object `id`, asks for. Text the field refuses is
    /// sent nowhere, so the scene never sees its number.
    fn edit(
        &self,
        id: ObjectId,
        field: Field,
        text: &str,
        number: EditNumber,
    ) -> Result<(), String> {
        let edit = Edit::parse(field, text).map_err(|error| error.to_string())?;
        self.change(Change::Edit(id, edit), number)
    }
}

/// The neighbour a `step` names: -1 for the previous in the authored order, +1 for the next.
fn toward(step: i32) -> Result<Toward, String> {
    Toward::from_offset(step).ok_or_else(|| "the step must be -1 or 1".to_owned())
}

/// Selects object `id`, or nothing for `null`.
#[tauri::command]
fn select(inbox: State<'_, Inbox>, id: Option<ObjectId>, number: EditNumber) -> Result<(), String> {
    inbox.change(Change::Select(id), number)
}

/// Moves the selection one object along the authored order: `step` is -1 for the previous, +1 for the next.
#[tauri::command]
fn move_selection(inbox: State<'_, Inbox>, step: i32, number: EditNumber) -> Result<(), String> {
    inbox.change(Change::Step(toward(step)?), number)
}

/// Adds a new object of `kind`, `brick` or `ball`, where the camera looks, and selects it. An unknown kind is
/// refused as Tauri reads the arguments.
#[tauri::command]
fn add_object(inbox: State<'_, Inbox>, kind: Kind, number: EditNumber) -> Result<(), String> {
    inbox.change(Change::Add(kind), number)
}

/// Adds a copy of object `id` right after it, and selects the copy.
#[tauri::command]
fn duplicate_object(
    inbox: State<'_, Inbox>,
    id: ObjectId,
    number: EditNumber,
) -> Result<(), String> {
    inbox.change(Change::Duplicate(id), number)
}

/// Takes object `id` out of the scene.
#[tauri::command]
fn delete_object(inbox: State<'_, Inbox>, id: ObjectId, number: EditNumber) -> Result<(), String> {
    inbox.change(Change::Delete(id), number)
}

/// Gives object `id` the name `name`: any text, which another object may share.
#[tauri::command]
fn rename_object(
    inbox: State<'_, Inbox>,
    id: ObjectId,
    name: String,
    number: EditNumber,
) -> Result<(), String> {
    inbox.change(Change::Rename(id, name), number)
}

/// Moves object `id` one place along the authored order: `step` is -1 toward the first, +1 toward the last.
#[tauri::command]
fn move_object(
    inbox: State<'_, Inbox>,
    id: ObjectId,
    step: i32,
    number: EditNumber,
) -> Result<(), String> {
    inbox.change(Change::Move(id, toward(step)?), number)
}

/// Sets one authored field of object `id`, by its name in `Field`, to the number `text` holds, in the field's
/// unit. Text that is not a number the field takes is refused with the reason and the field's range; an unknown
/// field is refused as Tauri reads the arguments.
#[tauri::command]
fn set_field(
    inbox: State<'_, Inbox>,
    id: ObjectId,
    field: Field,
    text: String,
    number: EditNumber,
) -> Result<(), String> {
    inbox.edit(id, field, &text, number)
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
    inbox.send(Message::Scene(Request::ToggleAnimate))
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
    parent: Parent,
    inbox: mpsc::Receiver<Message>,
    options: GpuOptions,
    start: Start,
    app: &AppHandle,
) {
    let panels = Box::new(TauriPanels(app.clone()));
    let code = match viewport::run(Host::Editor { parent, inbox }, options, start, panels) {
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
fn editor(options: GpuOptions, scene: Start) -> ExitCode {
    let (started, start) = mpsc::channel::<JoinHandle<()>>();
    let built = tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            select,
            move_selection,
            add_object,
            duplicate_object,
            delete_object,
            rename_object,
            move_object,
            set_field,
            toggle_animate,
            set_viewport_rect,
            request_scene
        ])
        .setup(move |app| {
            let window = app
                .get_webview_window(MAIN)
                .ok_or("tauri.conf.json makes no window labelled main")?;
            let parent = Parent::of(&window)?;
            let (inbox, messages) = mpsc::channel();
            app.manage(Inbox(inbox));
            let handle = app.handle().clone();
            let thread = thread::Builder::new()
                .name("viewport".to_owned())
                .spawn(move || render_thread(parent, messages, options, scene, &handle))?;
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
    use std::path::Path;
    use std::sync::mpsc;

    use o2_engine::ObjectId;
    use o2_gpu::{GpuOptions, PresentMode};
    use o2_renderer::Extent;

    use super::{
        Args, Command, Inbox, STANDALONE_SIZE, USAGE, context, parse, present_mode, start_line,
        toward,
    };
    use crate::scene::{Change, Edit, EditNumber, Field, Start, Toward};
    use crate::viewport::{Message, Request};

    fn command(line: &str) -> Result<Command, String> {
        parse(line.split_whitespace().map(str::to_owned))
    }

    fn args(line: &str) -> Result<Args, String> {
        match command(line)? {
            Command::Run(args) => Ok(args),
            Command::Version => Err(format!("{line}: read as a request for the version")),
        }
    }

    /// The JSON in `file`, a path from the editor's folder.
    fn json(file: &str) -> serde_json::Value {
        let path = Path::new(env!("CARGO_MANIFEST_DIR")).join(file);
        serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap()
    }

    #[test]
    fn no_arguments_run_the_editor_with_fifo_and_tower_fall() {
        let expected = Args {
            standalone: None,
            options: GpuOptions {
                present: PresentMode::Fifo,
                validate: false,
            },
            start: Start::TowerFall,
        };
        assert_eq!(args(""), Ok(expected));
    }

    #[test]
    fn empty_starts_the_scene_with_no_object_in_the_editor_and_standalone() {
        let editor = args("--empty").unwrap();
        assert_eq!((editor.standalone, editor.start), (None, Start::Empty));
        for line in ["--standalone --empty", "--empty --standalone"] {
            let standalone = args(line).unwrap();
            assert_eq!(standalone.standalone, Some(STANDALONE_SIZE), "{line}");
            assert_eq!(standalone.start, Start::Empty, "{line}");
        }
        let sized = args("--empty --standalone --size 800x600 --validate").unwrap();
        assert_eq!(sized.start, Start::Empty);
        assert!(sized.options.validate);
        assert_eq!(args("--standalone").unwrap().start, Start::TowerFall);
        assert!(USAGE.contains("[--empty]"), "{USAGE}");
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
            GpuOptions {
                present: PresentMode::Immediate,
                validate: true
            }
        );
    }

    #[test]
    fn present_modes_parse_from_their_command_line_words() {
        for (word, mode) in [
            ("fifo", PresentMode::Fifo),
            ("mailbox", PresentMode::Mailbox),
            ("immediate", PresentMode::Immediate),
        ] {
            assert_eq!(present_mode(word), Some(mode));
            assert_eq!(mode.name(), word);
        }
        assert_eq!(present_mode("vsync"), None);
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

    #[test]
    fn version_is_asked_for_alone() {
        assert_eq!(command("--version"), Ok(Command::Version));
        for line in [
            "--version --standalone",
            "--standalone --version",
            "--version --version",
            "--validate --version",
            "--standalone --size 800x600 --version",
            "--present --version",
            "--version fifo",
            "--version --empty",
            "--empty --version",
        ] {
            assert_eq!(
                command(line),
                Err("--version takes no other argument".to_owned()),
                "{line}"
            );
        }
    }

    #[test]
    fn the_start_line_reports_the_shared_build_version() {
        assert_eq!(
            start_line(),
            format!("version: {}", o2_build_info::build_version())
        );
    }

    #[test]
    fn a_step_of_one_names_a_neighbour_and_any_other_is_refused() {
        assert_eq!(toward(-1), Ok(Toward::Previous));
        assert_eq!(toward(1), Ok(Toward::Next));
        for step in [0, 2, -2, i32::MIN] {
            assert_eq!(toward(step), Err("the step must be -1 or 1".to_owned()));
        }
    }

    #[test]
    fn a_fields_text_is_sent_as_its_edit_and_refused_text_sends_nothing() {
        let (sender, inbox) = mpsc::channel();
        let panels = Inbox(sender);
        let ball = ObjectId(0);
        let number: EditNumber = serde_json::from_value(serde_json::json!(4)).unwrap();
        for text in ["", "abc", "NaN", "1e39", "90.5"] {
            let refused = panels.edit(ball, Field::RotationX, text, number);
            let reason = refused.unwrap_err();
            assert!(reason.contains("-90 to 90 degrees"), "{text}: {reason}");
            assert!(inbox.try_recv().is_err(), "{text}");
        }
        panels
            .edit(ball, Field::RotationX, " -45.5", number)
            .unwrap();
        let Ok(Message::Scene(Request::Change(sent, under))) = inbox.try_recv() else {
            panic!("the edit was not sent")
        };
        let edit = Edit::parse(Field::RotationX, "-45.5").unwrap();
        assert_eq!((sent, under), (Change::Edit(ball, edit), number));
    }

    #[test]
    fn tauri_takes_the_app_version_from_the_package() {
        let context = context();
        assert_eq!(context.config().version, None);
        assert_eq!(
            context.package_info().version.to_string(),
            env!("CARGO_PKG_VERSION")
        );
    }

    #[test]
    fn the_release_number_is_written_in_no_file_of_the_editor() {
        assert_eq!(json("tauri.conf.json").get("version"), None);
        assert_eq!(json("ui/package.json").get("version"), None);
        let lock = json("ui/package-lock.json");
        assert_eq!(lock.get("version"), None);
        // The lock's entry for the UI package itself; a dependency's entry keeps its own version.
        let ui = lock
            .get("packages")
            .and_then(|packages| packages.get(""))
            .and_then(serde_json::Value::as_object)
            .unwrap();
        assert_eq!(ui.get("version"), None);
        assert!(ui.contains_key("dependencies"), "{ui:?}");
    }
}
