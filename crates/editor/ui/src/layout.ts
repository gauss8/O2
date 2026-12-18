// The workspace's widths, in CSS pixels: the two side panels, their dividers and the viewport between them.
// Design: docs/design/editor.md.

/** The two side panels. */
export type Side = "outliner" | "inspector";

export const SIDES: Side[] = ["outliner", "inspector"];

export const START_PANEL = 240;
export const MIN_PANEL = 180;
/** The largest share of the window's width one panel takes. */
export const MAX_PANEL_SHARE = 0.35;
/** A collapsed panel's strip, which holds only its restore button. */
export const COLLAPSED = 28;
export const DIVIDER = 6;
/** The width the viewport keeps where the window allows. */
export const MIN_VIEWPORT = 200;
/** How far a divider moves for one arrow key. */
export const KEY_STEP = 16;

/** One panel as the dev left it: the width it was given, and whether it is collapsed. */
export interface PanelState {
  wanted: number;
  collapsed: boolean;
}

/**
 * The width a panel is given for `wanted` in a window this wide: at least MIN_PANEL and at most
 * MAX_PANEL_SHARE of the window. Where the window is too narrow for both, the share wins.
 */
export function clampPanel(wanted: number, windowWidth: number): number {
  return Math.min(Math.max(wanted, MIN_PANEL), windowWidth * MAX_PANEL_SHARE);
}

/**
 * Each panel's width in a window this wide. A collapsed panel is its strip; an open one is its clamped
 * width, then, where the viewport would be under MIN_VIEWPORT, the open panels give up the difference
 * evenly, each down to the strip's width, so the panels shrink before the viewport does.
 */
export function panelWidths(panels: Record<Side, PanelState>, windowWidth: number): Record<Side, number> {
  const widths: Record<Side, number> = { outliner: 0, inspector: 0 };
  const open = SIDES.filter((side) => !panels[side].collapsed);
  for (const side of SIDES) {
    widths[side] = panels[side].collapsed ? COLLAPSED : clampPanel(panels[side].wanted, windowWidth);
  }
  const viewport = windowWidth - widths.outliner - widths.inspector - open.length * DIVIDER;
  let short = MIN_VIEWPORT - viewport;
  open.forEach((side, index) => {
    if (short <= 0) {
      return;
    }
    const share = short / (open.length - index);
    const given = Math.max(0, Math.min(share, widths[side] - COLLAPSED));
    widths[side] -= given;
    short -= given;
  });
  return widths;
}
