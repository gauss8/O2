// The editor's workspace. React owns the layout: a toolbar across the top; below it the outliner, a divider,
// an empty element the native viewport is placed over, a divider and the inspector. Rust owns the scene: the
// panels send it requests and mirror what its `scene` event says. Design: docs/design/editor.md.

import { useCallback, useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import type { UnlistenFn } from "@tauri-apps/api/event";
import { Inspector } from "./Inspector";
import { Outliner } from "./Outliner";
import { Divider, Panel } from "./Panel";
import { DIVIDER, MIN_PANEL, MAX_PANEL_SHARE, START_PANEL, clampPanel, panelWidths } from "./layout";
import type { PanelState, Side } from "./layout";
import type { ObjectId, Outline, SendChange } from "./scene";
import { useViewportRect } from "./viewportRect";

/** What a status line is about. */
type NoteKey = "scene" | "focus" | "selection" | "change" | "animate" | "viewport";
const NOTE_ORDER: NoteKey[] = ["scene", "focus", "selection", "change", "animate", "viewport"];
const PLAYBACK = ["Play", "Pause", "Step", "Reset"];
/** How often the outline is asked for again until the first `scene` event arrives. */
const SCENE_RETRY_MS = 1000;

/** The panels' one counter of numbered changes, the selection's included, and their one queue of sends. */
interface Sending {
  /** Settles once the command of every change so far is answered: the next is sent then. */
  queue: Promise<void>;
  /** The number of the last change sent or queued, and at least the last Rust has noted: each takes the next. */
  last: number;
  /**
   * The numbers given out that the scene may still have to answer. One goes when its command is rejected,
   * since it never reached the scene, or once an outline that answers it is on screen.
   */
  waiting: number[];
}

const notChanged = (reason: string): string => `The scene was not changed: ${reason}`;

export function App() {
  const [outline, setOutline] = useState<Outline | null>(null);
  const [viewportHasKeyboard, setViewportHasKeyboard] = useState(false);
  // One line for each thing whose command failed, kept until a command for that same thing next succeeds.
  const [notes, setNotes] = useState<Partial<Record<NoteKey, string>>>({});
  const [panels, setPanels] = useState<Record<Side, PanelState>>({
    outliner: { wanted: START_PANEL, collapsed: false },
    inspector: { wanted: START_PANEL, collapsed: false },
  });
  const [windowWidth, setWindowWidth] = useState(window.innerWidth);
  const viewportRef = useRef<HTMLDivElement | null>(null);
  const sending = useRef<Sending>({ queue: Promise.resolve(), last: 0, waiting: [] });

  const note = useCallback((key: NoteKey, error: string | null) => {
    setNotes((previous) => {
      const next = { ...previous };
      if (error === null) {
        delete next[key];
      } else {
        next[key] = error;
      }
      return next;
    });
  }, []);

  const widths = panelWidths(panels, windowWidth);
  const viewportResult = useCallback((error: string | null) => note("viewport", error), [note]);
  useViewportRect(
    viewportRef,
    `${widths.outliner},${widths.inspector},${panels.outliner.collapsed},${panels.inspector.collapsed}`,
    viewportResult,
  );

  useEffect(() => {
    const onResize = (): void => setWindowWidth(window.innerWidth);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  // Listen first, then send one `request_scene`, whatever came first: it asks for the outline and the
  // keyboard's state. It is sent again each SCENE_RETRY_MS until a `scene` event comes, since a queued
  // request reports no lost answer.
  useEffect(() => {
    let stopped = false;
    let arrived = false;
    let retry: number | undefined;
    const scene = listen<Outline>("scene", (event) => {
      arrived = true;
      window.clearInterval(retry);
      // Rust keeps the number it noted across a reload of this page, so the counter starts again from the
      // highest number an event has shown: a new change's number is then above every one Rust has noted.
      // Set here, before the outline that enables the change controls is rendered.
      sending.current.last = Math.max(sending.current.last, event.payload.applied);
      setOutline(event.payload);
    });
    const focus = listen<boolean>("viewport-focus", (event) => setViewportHasKeyboard(event.payload));
    const listening: Promise<UnlistenFn>[] = [scene, focus];
    const failed = (cause: unknown): void =>
      note("scene", `The scene could not be followed: ${String(cause)}`);
    const askForScene = (): Promise<void> => invoke("request_scene").then(() => note("scene", null));
    focus
      .then(() => note("focus", null))
      .catch((cause: unknown) => note("focus", `The viewport's keyboard cannot be shown: ${String(cause)}`));
    Promise.allSettled([focus])
      .then(() => scene)
      .then(() => {
        if (stopped) {
          return undefined;
        }
        if (!arrived) {
          retry = window.setInterval(() => {
            askForScene().catch(failed);
          }, SCENE_RETRY_MS);
        }
        return askForScene();
      })
      .catch(failed);
    return () => {
      stopped = true;
      window.clearInterval(retry);
      for (const unlisten of listening) {
        unlisten.then((stop) => stop()).catch(() => undefined);
      }
    };
  }, [note]);

  // Every numbered change, the outliner's, the inspector's and the selection's, takes its number and its turn
  // here. A change whose command is rejected still lets the next be sent.
  const change = useCallback<SendChange>((command, args) => {
    const shared = sending.current;
    shared.last += 1;
    const number = shared.last;
    shared.waiting.push(number);
    const answered = shared.queue.then(() => invoke<void>(command, { ...args, number }));
    shared.queue = answered.catch(() => {
      shared.waiting = shared.waiting.filter((other) => other !== number);
    });
    return { number, answered };
  }, []);

  // Whether the scene has answered every change sent so far, in the outline rendered here, whose selection
  // the controls name. The numbers are read when a control asks, so a change sent since this render counts.
  const applied = outline?.applied ?? 0;
  const sceneAnswered = (): boolean => sending.current.waiting.every((number) => number <= applied);
  // Runs once the outline is on screen, never as its event arrives: until then the controls still name the
  // selection of the outline before it.
  useEffect(() => {
    sending.current.waiting = sending.current.waiting.filter((number) => number > applied);
  }, [applied]);

  const ask = (command: string, args: Record<string, unknown>): void => {
    change(command, args)
      .answered.then(() => note("selection", null))
      .catch((cause: unknown) => note("selection", `The selection did not change: ${String(cause)}`));
  };
  const select = (id: ObjectId): void => ask("select", { id });
  const step = (offset: -1 | 1): void => ask("move_selection", { step: offset });

  // The outliner shows no result of its own: the list is what the next `scene` event says, and the toolbar
  // shows a rejected command and the outline's refusal.
  const changeObjects = (command: string, args: Record<string, unknown>): void => {
    change(command, args)
      .answered.then(() => note("change", null))
      .catch((cause: unknown) => note("change", notChanged(String(cause))));
  };
  // The inspector shows a rejected command under its fields; one that reaches the scene clears the toolbar's
  // line for a command rejected before it, as the outliner's do.
  const changeField: SendChange = (command, args) => {
    const sent = change(command, args);
    sent.answered.then(
      () => note("change", null),
      () => undefined,
    );
    return sent;
  };

  // Rust owns Animate: a click asks it to flip, and the box shows only what the `scene` event says, so two
  // quick clicks are two flips, and a refused one changes nothing.
  const toggleAnimate = (): void => {
    invoke("toggle_animate")
      .then(() => note("animate", null))
      .catch((cause: unknown) => note("animate", `Animate was not toggled: ${String(cause)}`));
  };

  const setPanel = (side: Side, change: Partial<PanelState>): void =>
    setPanels((previous) => ({ ...previous, [side]: { ...previous[side], ...change } }));
  // The outliner's divider is at its right edge, the inspector's at its left.
  const dragTo = (side: Side) => (clientX: number) => {
    const wanted = side === "outliner" ? clientX - DIVIDER / 2 : window.innerWidth - clientX - DIVIDER / 2;
    setPanel(side, { wanted: clampPanel(wanted, window.innerWidth) });
  };
  const stepBy = (side: Side) => (dx: number) => {
    const wanted = side === "outliner" ? widths.outliner + dx : widths.inspector - dx;
    setPanel(side, { wanted: clampPanel(wanted, window.innerWidth) });
  };
  const divider = (side: Side, label: string) =>
    panels[side].collapsed ? null : (
      <Divider
        label={label}
        value={widths[side]}
        min={Math.min(MIN_PANEL, windowWidth * MAX_PANEL_SHARE)}
        max={windowWidth * MAX_PANEL_SHARE}
        onDrag={dragTo(side)}
        onStep={stepBy(side)}
      />
    );

  const selected = outline?.objects.find((object) => object.id === outline.selected) ?? null;
  // A command that was rejected is shown over the scene's own refusal while both hold.
  const refused = outline?.refused ?? null;
  const lines: typeof notes = refused === null ? notes : { change: notChanged(refused), ...notes };

  return (
    <div className="workspace">
      <div role="toolbar" aria-label="Playback" className="toolbar">
        {PLAYBACK.map((label) => (
          <button key={label} type="button" disabled title={`${label}: playback is not built yet`}>
            {label}
          </button>
        ))}
        <label className="toggle">
          <input type="checkbox" checked={outline?.animate ?? false} onChange={toggleAnimate} />
          Animate
        </label>
        <div role="status" className="notes">
          {NOTE_ORDER.map((key) =>
            lines[key] === undefined ? null : (
              <span key={key} className="error">
                {lines[key]}
              </span>
            ),
          )}
        </div>
      </div>
      <div className="main">
        <Panel
          title="Outliner"
          side="left"
          width={widths.outliner}
          collapsed={panels.outliner.collapsed}
          onCollapsed={(collapsed) => setPanel("outliner", { collapsed })}
        >
          <Outliner
            outline={outline}
            onSelect={select}
            onStep={step}
            onChange={changeObjects}
            sceneAnswered={sceneAnswered}
            shown={!panels.outliner.collapsed}
          />
        </Panel>
        {divider("outliner", "Resize the outliner")}
        <div className={viewportHasKeyboard ? "viewport-frame active" : "viewport-frame"}>
          <div ref={viewportRef} className="viewport" />
        </div>
        {divider("inspector", "Resize the inspector")}
        <Panel
          title="Inspector"
          side="right"
          width={widths.inspector}
          collapsed={panels.inspector.collapsed}
          onCollapsed={(collapsed) => setPanel("inspector", { collapsed })}
        >
          <Inspector object={selected} applied={applied} change={changeField} />
        </Panel>
      </div>
    </div>
  );
}
