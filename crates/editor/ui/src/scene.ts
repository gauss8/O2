// What the render thread tells the panels of the scene, as its `scene` event carries it, and the names the
// panels send back. Rust owns the scene: these are a mirror, replaced whole by each event. Design:
// docs/design/editor.md.

/** An object's index in scene order, which names it for the whole run. */
export type ObjectId = number;

/** One object: its id, its name and its authored fields (centre and size in world units, hue in degrees). */
export interface ObjectOutline {
  id: ObjectId;
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
  hue: number;
}

/**
 * Every object in scene order, the selection, whether the scripted motion is on, and the number of the last
 * edit Rust applied (0 for none).
 */
export interface Outline {
  objects: ObjectOutline[];
  selected: ObjectId | null;
  animate: boolean;
  applied: number;
}

/** An authored field, as the `set_field` command names it. */
export type Field = "x" | "y" | "width" | "height" | "hue";

/** The inspector's fields, in the order it shows them. */
export const FIELDS: Field[] = ["x", "y", "width", "height", "hue"];

export const LABELS: Record<Field, string> = { x: "X", y: "Y", width: "Width", height: "Height", hue: "Hue" };
