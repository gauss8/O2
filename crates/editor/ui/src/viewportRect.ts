// Reports the viewport element's rectangle to Rust, which places the native viewport over it. Design:
// docs/design/editor.md.

import { useEffect, useLayoutEffect, useRef } from "react";
import type { RefObject } from "react";
import { invoke } from "@tauri-apps/api/core";

/** A rectangle in physical pixels, from the top-left of the webview's client area. */
interface PixelRect {
  x: number;
  y: number;
  width: number;
  height: number;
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
 * or the window, on a change of devicePixelRatio, and after each render in which `layout` changed. A
 * ResizeObserver fires on a change of size and not on a move alone, so a layout change React makes itself
 * (a divider step, a collapse, a restore) is reported by the last. A rectangle the same as the last one sent
 * is not sent. `onResult` gets null when Rust takes a rectangle, and why when it does not.
 */
export function useViewportRect(
  ref: RefObject<HTMLDivElement | null>,
  layout: string,
  onResult: (error: string | null) => void,
): void {
  const report = useRef<(() => void) | null>(null);

  useEffect(() => {
    const element = ref.current;
    if (element === null) {
      return;
    }
    let last = "";
    const send = (): void => {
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
    report.current = send;

    // A media query on the current ratio fires once when the ratio leaves it, so it is made anew each time.
    let scaleQuery: MediaQueryList | null = null;
    const onScale = (): void => {
      watchScale();
      send();
    };
    const watchScale = (): void => {
      scaleQuery?.removeEventListener("change", onScale);
      scaleQuery = window.matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`);
      scaleQuery.addEventListener("change", onScale);
    };

    const observer = new ResizeObserver(send);
    observer.observe(element);
    window.addEventListener("resize", send);
    watchScale();
    send();
    return () => {
      report.current = null;
      observer.disconnect();
      window.removeEventListener("resize", send);
      scaleQuery?.removeEventListener("change", onScale);
    };
  }, [ref, onResult]);

  // After the DOM holds the new layout and before it is painted.
  useLayoutEffect(() => {
    report.current?.();
  }, [layout]);
}
