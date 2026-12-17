// The editor's layout and inspector. React owns the layout: the inspector, the divider, and an empty element
// the native viewport is placed over. Rust owns the scene; the inspector sends it the few fields it edits, and
// nothing of the scene comes back. Design: docs/design/editor.md.

import { useCallback, useEffect, useRef, useState } from "react";
import type { ChangeEvent, CSSProperties, PointerEvent, RefObject } from "react";
import { invoke } from "@tauri-apps/api/core";

/** The square's authored fields: centre in world units, side in world units, hue in degrees. */
interface SquareFields {
  x: number;
  y: number;
  size: number;
  hue: number;
}

type Field = keyof SquareFields;

/** A rectangle in physical pixels, from the top-left of the webview's client area. */
interface PixelRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

const START: SquareFields = { x: 0, y: 0, size: 1, hue: 30 };
const LABELS: Record<Field, string> = { x: "X", y: "Y", size: "Size", hue: "Hue" };

/** What an error line is about: a field, the starting square, the Animate toggle, or the viewport's place. */
type ErrorKey = Field | "start" | "animate" | "viewport";
/** The order the error lines are shown in. */
const ERROR_ORDER: ErrorKey[] = ["start", "x", "y", "size", "hue", "animate", "viewport"];
const START_PANEL = 300;
const MIN_PANEL = 180;
/** The largest share of the window's width the panel takes; `panelWidthFor` gives the rule. */
const MAX_PANEL_SHARE = 0.8;
const DIVIDER = 6;

/**
 * The panel's width, in CSS pixels, for the width wanted (the start, or where the divider was dragged) in a
 * window this wide: at least MIN_PANEL and at most MAX_PANEL_SHARE of the window. Where the window is too
 * narrow for both, the share wins and the panel goes under MIN_PANEL, so the divider and the viewport keep
 * the rest of the window.
 */
function panelWidthFor(wanted: number, windowWidth: number): number {
  return Math.min(Math.max(wanted, MIN_PANEL), windowWidth * MAX_PANEL_SHARE);
}

/**
 * The element's rectangle in physical pixels: CSS pixels times devicePixelRatio, the left and top edges
 * floored and the right and bottom ceiled, so the viewport covers every pixel the element touches.
 */
function physicalRect(element: HTMLElement): PixelRect {
  const scale = window.devicePixelRatio;
  const box = element.getBoundingClientRect();
  const left = Math.floor(box.left * scale);
  const top = Math.floor(box.top * scale);
  const right = Math.ceil(box.right * scale);
  const bottom = Math.ceil(box.bottom * scale);
  return { x: left, y: top, width: Math.max(0, right - left), height: Math.max(0, bottom - top) };
}

/**
 * Reports the element's physical rectangle to Rust whenever it may have changed: on a resize of the element
 * or the window, and on a change of devicePixelRatio. A rectangle the same as the last one sent is not sent.
 * `onResult` gets null when Rust takes a rectangle, and why when it does not.
 */
function useViewportRect(ref: RefObject<HTMLDivElement | null>, onResult: (error: string | null) => void): void {
  useEffect(() => {
    const element = ref.current;
    if (element === null) {
      return;
    }
    let last = "";
    const report = (): void => {
      const rect = physicalRect(element);
      const key = `${rect.x},${rect.y},${rect.width},${rect.height}`;
      if (key === last) {
        return;
      }
      last = key;
      invoke("set_viewport_rect", { ...rect })
        .then(() => onResult(null))
        .catch((cause: unknown) => onResult(`The viewport could not be placed: ${String(cause)}`));
    };

    // A media query on the current ratio fires once when the ratio leaves it, so it is made anew each time.
    let scaleQuery: MediaQueryList | null = null;
    const onScale = (): void => {
      watchScale();
      report();
    };
    const watchScale = (): void => {
      scaleQuery?.removeEventListener("change", onScale);
      scaleQuery = window.matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`);
      scaleQuery.addEventListener("change", onScale);
    };

    const observer = new ResizeObserver(report);
    observer.observe(element);
    window.addEventListener("resize", report);
    watchScale();
    report();
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", report);
      scaleQuery?.removeEventListener("change", onScale);
    };
  }, [ref, onResult]);
}

const styles: Record<string, CSSProperties> = {
  root: { display: "flex", height: "100%" },
  panel: { boxSizing: "border-box", padding: 12, overflow: "auto", flex: "none" },
  divider: { width: DIVIDER, flex: "none", cursor: "col-resize", background: "#3a3b3f", touchAction: "none" },
  viewport: { flex: 1, minWidth: 0, background: "#000" },
  row: { display: "grid", gridTemplateColumns: "56px 1fr", alignItems: "center", gap: 8, marginBottom: 8 },
  input: { width: "100%", boxSizing: "border-box" },
  error: { color: "#ff8a80", marginTop: 12, whiteSpace: "pre-wrap" },
  hint: { color: "#9a9a9a", marginTop: 16, lineHeight: 1.5 },
};

export function App() {
  const [text, setText] = useState<Record<Field, string>>({
    x: String(START.x),
    y: String(START.y),
    size: String(START.size),
    hue: String(START.hue),
  });
  const [animate, setAnimate] = useState(false);
  // One error line for each thing that failed, kept until that same thing next succeeds or, for a field, is
  // edited again: a field's line stays while the text the scene refused still shows in it.
  const [errors, setErrors] = useState<Partial<Record<ErrorKey, string>>>({});
  const [wantedPanel, setWantedPanel] = useState(START_PANEL);
  const [windowWidth, setWindowWidth] = useState(window.innerWidth);
  const dragging = useRef(false);
  const viewportRef = useRef<HTMLDivElement | null>(null);
  // The last square the scene took. An edit is sent as this square with the one field changed, so a value
  // the scene refuses is not sent again with later edits of other fields.
  const accepted = useRef<SquareFields>(START);
  // Edits are sent one after another, each built on what the one before left in `accepted`.
  const sending = useRef<Promise<void>>(Promise.resolve());

  const noteResult = useCallback((key: ErrorKey, error: string | null) => {
    setErrors((previous) => {
      const next = { ...previous };
      if (error === null) {
        delete next[key];
      } else {
        next[key] = error;
      }
      return next;
    });
  }, []);
  const viewportResult = useCallback((error: string | null) => noteResult("viewport", error), [noteResult]);
  useViewportRect(viewportRef, viewportResult);

  useEffect(() => {
    const onResize = (): void => setWindowWidth(window.innerWidth);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  // What each field shows, for a refusal to check that the text it refused is still there.
  const shown = useRef<Record<Field, string>>(text);
  const send = useCallback(
    (change: Partial<SquareFields>, key: ErrorKey, typed: string, stillShown: () => boolean) => {
      sending.current = sending.current.then(async () => {
        const next = { ...accepted.current, ...change };
        try {
          await invoke("set_object", { ...next });
          accepted.current = next;
          noteResult(key, null);
        } catch (cause) {
          if (stillShown()) {
            noteResult(key, `${typed} was not applied: ${String(cause)}`);
          }
        }
      });
    },
    [noteResult],
  );

  // The inspector's fields are the authored state, so Rust starts from them.
  useEffect(() => send(START, "start", "The starting square", () => true), [send]);

  const edit = (field: Field) => (event: ChangeEvent<HTMLInputElement>) => {
    const value = event.target.value;
    setText((previous) => ({ ...previous, [field]: value }));
    shown.current = { ...shown.current, [field]: value };
    noteResult(field, null);
    const parsed = Number(value);
    if (value.trim() === "" || !Number.isFinite(parsed)) {
      return;
    }
    send({ [field]: parsed }, field, `${LABELS[field]} ${value}`, () => shown.current[field] === value);
  };

  const toggleAnimate = (event: ChangeEvent<HTMLInputElement>) => {
    const next = event.target.checked;
    setAnimate(next);
    invoke("set_animate", { animate: next })
      .then(() => noteResult("animate", null))
      .catch((cause: unknown) => noteResult("animate", `Animate was not applied: ${String(cause)}`));
  };

  const startDrag = (event: PointerEvent<HTMLDivElement>) => {
    event.currentTarget.setPointerCapture(event.pointerId);
    dragging.current = true;
  };
  const drag = (event: PointerEvent<HTMLDivElement>) => {
    if (!dragging.current) {
      return;
    }
    setWantedPanel(panelWidthFor(event.clientX - DIVIDER / 2, window.innerWidth));
  };
  const endDrag = () => {
    dragging.current = false;
  };

  // Text fields, not number fields, so every key typed shows in the field: the check that keys typed here
  // never reach the viewport can see where they went. Text that is not a number is kept and not sent.
  const field = (name: Field) => (
    <label style={styles.row}>
      <span>{LABELS[name]}</span>
      <input style={styles.input} type="text" inputMode="decimal" value={text[name]} onChange={edit(name)} />
    </label>
  );
  const typedHue = Number(text.hue);
  const sliderHue = text.hue.trim() !== "" && Number.isFinite(typedHue) ? typedHue : accepted.current.hue;

  return (
    <div style={styles.root}>
      <aside style={{ ...styles.panel, width: panelWidthFor(wantedPanel, windowWidth) }}>
        <h3 style={{ marginTop: 0 }}>Square</h3>
        {field("x")}
        {field("y")}
        {field("size")}
        {field("hue")}
        <label style={styles.row}>
          <span />
          <input style={styles.input} type="range" min="0" max="360" step="1" value={sliderHue} onChange={edit("hue")} />
        </label>
        <label style={styles.row}>
          <span>Animate</span>
          <input type="checkbox" checked={animate} onChange={toggleAnimate} />
        </label>
        {ERROR_ORDER.map((key) =>
          errors[key] === undefined ? null : (
            <div key={key} style={styles.error}>
              {errors[key]}
            </div>
          ),
        )}
        <div style={styles.hint}>
          Viewport: a left click gives it the keyboard, then W A S D pan. Hold the right button and move to
          pan; Escape or the button's release lets go. The wheel zooms.
        </div>
      </aside>
      <div
        role="separator"
        aria-orientation="vertical"
        style={styles.divider}
        onPointerDown={startDrag}
        onPointerMove={drag}
        onPointerUp={endDrag}
        onLostPointerCapture={endDrag}
      />
      <div ref={viewportRef} style={styles.viewport} />
    </div>
  );
}
