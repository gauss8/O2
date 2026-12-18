// A side panel that collapses to a strip, and the divider that resizes it. Design: docs/design/editor.md.

import { useEffect, useRef } from "react";
import type { KeyboardEvent, PointerEvent, ReactNode } from "react";
import { COLLAPSED, DIVIDER, KEY_STEP } from "./layout";

interface PanelProps {
  title: string;
  width: number;
  collapsed: boolean;
  onCollapsed: (collapsed: boolean) => void;
  /** Which side of the window the panel is on, for the arrows on its buttons. */
  side: "left" | "right";
  children: ReactNode;
}

/**
 * A panel with a header and a collapse button; collapsed, a strip of COLLAPSED pixels holding only a restore
 * button. Its content stays mounted while collapsed, only hidden, so what it holds (typed text, a refusal's
 * red line, edits still being sent) lives on across a collapse; hidden, none of it takes the keyboard. The
 * keyboard follows the dev's toggle: from the collapse button to the restore button and back.
 */
export function Panel({ title, width, collapsed, onCollapsed, side, children }: PanelProps) {
  const collapseButton = useRef<HTMLButtonElement | null>(null);
  const restoreButton = useRef<HTMLButtonElement | null>(null);
  const refocus = useRef(false);
  useEffect(() => {
    if (refocus.current) {
      refocus.current = false;
      (collapsed ? restoreButton : collapseButton).current?.focus();
    }
  }, [collapsed]);
  const set = (next: boolean): void => {
    refocus.current = true;
    onCollapsed(next);
  };
  // Each arrow points the way the panel's inner edge will move.
  const collapseArrow = side === "left" ? "‹" : "›";
  const restoreArrow = side === "left" ? "›" : "‹";
  const name = title.toLowerCase();

  return (
    <aside
      className={collapsed ? "panel collapsed" : "panel"}
      style={{ width: collapsed ? COLLAPSED : width }}
      aria-label={title}
    >
      <button
        ref={restoreButton}
        type="button"
        className="strip-button"
        hidden={!collapsed}
        aria-expanded={false}
        aria-label={`Restore the ${name}`}
        title={`Restore the ${name}`}
        onClick={() => set(false)}
      >
        {restoreArrow}
      </button>
      <div className="panel-content" hidden={collapsed}>
        <header className="panel-header">
          <h2>{title}</h2>
          <button
            ref={collapseButton}
            type="button"
            aria-expanded={true}
            aria-label={`Collapse the ${name}`}
            title={`Collapse the ${name}`}
            onClick={() => set(true)}
          >
            {collapseArrow}
          </button>
        </header>
        <div className="panel-body">{children}</div>
      </div>
    </aside>
  );
}

interface DividerProps {
  /** What the divider resizes, for its accessible name. */
  label: string;
  /** The panel's width now, and its bounds, for assistive technology. */
  value: number;
  min: number;
  max: number;
  /** The divider's new centre, in CSS pixels from the window's left edge, while it is dragged. */
  onDrag: (clientX: number) => void;
  /** An arrow key moved the divider this many CSS pixels: negative left, positive right. */
  onStep: (dx: number) => void;
}

/**
 * A vertical divider, dragged with the pointer or moved KEY_STEP pixels by ArrowLeft and ArrowRight while it
 * has the keyboard. A drag takes pointer capture of the one pointer that began it, and only that pointer's
 * events move or end it. It ends when the primary button comes up, when the capture is lost, or when the
 * window loses focus.
 */
export function Divider({ label, value, min, max, onDrag, onStep }: DividerProps) {
  // The element and pointer of the drag under way, or null.
  const drag = useRef<{ element: HTMLDivElement; pointerId: number } | null>(null);
  // Ends a drag, and lets the pointer go if the divider still holds it.
  const stop = (): void => {
    const held = drag.current;
    drag.current = null;
    if (held !== null && held.element.hasPointerCapture(held.pointerId)) {
      held.element.releasePointerCapture(held.pointerId);
    }
  };
  useEffect(() => {
    window.addEventListener("blur", stop);
    return () => window.removeEventListener("blur", stop);
  }, []);

  const ours = (event: PointerEvent<HTMLDivElement>): boolean => drag.current?.pointerId === event.pointerId;
  const start = (event: PointerEvent<HTMLDivElement>): void => {
    if (drag.current !== null) {
      return;
    }
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { element: event.currentTarget, pointerId: event.pointerId };
  };
  const move = (event: PointerEvent<HTMLDivElement>): void => {
    if (!ours(event)) {
      return;
    }
    // `pointerup` comes only once the last button is up, so a primary button let go while another stays
    // down is seen here.
    if ((event.buttons & 1) === 0) {
      stop();
      return;
    }
    onDrag(event.clientX);
  };
  const end = (event: PointerEvent<HTMLDivElement>): void => {
    if (ours(event)) {
      drag.current = null;
    }
  };
  const key = (event: KeyboardEvent<HTMLDivElement>): void => {
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      onStep(event.key === "ArrowLeft" ? -KEY_STEP : KEY_STEP);
    }
  };

  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      aria-valuenow={Math.round(value)}
      aria-valuemin={Math.round(min)}
      aria-valuemax={Math.round(max)}
      tabIndex={0}
      className="divider"
      style={{ width: DIVIDER }}
      onPointerDown={start}
      onPointerMove={move}
      onPointerUp={end}
      onLostPointerCapture={end}
      onKeyDown={key}
    />
  );
}
