// What the render thread tells the panels of the scene, as its `scene` event carries it, and the names the
// panels send back. Rust owns the scene: these are a mirror, replaced whole by each event. Design:
// docs/design/editor.md.

/** An object's id in the authored state: handed out once and never reused, so it names one object or none. */
export type ObjectId = number;

/** Which shape an object has. */
export type Kind = "brick" | "ball";

/**
 * One object: its id, its name, its kind, the rectangle the viewport's front view gives it (centre and size in
 * metres) and the hue it is drawn in, in degrees.
 */
export interface ObjectOutline {
  id: ObjectId;
  name: string;
  kind: Kind;
  x: number;
  y: number;
  width: number;
  height: number;
  hue: number;
}

/**
 * Every object in the authored order, the selection, whether the scripted motion is on, the number of the
 * last change Rust noted, made or refused (0 for none), and why the last change to the authored state was
 * refused, null where it was made. A change of the selection leaves that reason as it was.
 */
export interface Outline {
  objects: ObjectOutline[];
  selected: ObjectId | null;
  animate: boolean;
  applied: number;
  refused: string | null;
}

/** An authored field, as the `set_field` command names it. */
export type Field = "x" | "y" | "width" | "height";

/** The inspector's fields, in the order it shows them. */
export const FIELDS: Field[] = ["x", "y", "width", "height"];

export const LABELS: Record<Field, string> = { x: "X", y: "Y", width: "Width", height: "Height" };

/** One numbered change, of the authored state or the selection, on its way to Rust. */
export interface Sent {
  /** The change's number: an outline whose `applied` is at least this holds the change, or its refusal. */
  number: number;
  /**
   * Settles when the command is answered: resolved where the change reached the render thread, which says
   * nothing of whether the scene made it; rejected where the command refused it or could not send it.
   */
  answered: Promise<void>;
}

/**
 * Sends one numbered change to the scene, of the authored state or the selection, as its command and the
 * command's arguments but the number. The change takes the next number of the panels' one counter, and is
 * sent once the command of every change before it has been answered, so Rust receives the changes in number
 * order.
 */
export type SendChange = (command: string, args: Record<string, unknown>) => Sent;
