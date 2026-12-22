// What the render thread tells the panels of the scene, as its `scene` event carries it, and the names the
// panels send back. Rust owns the scene: these are a mirror, replaced whole by each event. Design:
// docs/design/editor.md.

/** An object's id in the authored state: handed out once and never reused, so it names one object or none. */
export type ObjectId = number;

/** Which shape an object has. */
export type Kind = "brick" | "ball";

/**
 * One object: its id, its name, its kind, its authored fields, each in the unit its group in `GROUPS` names, and
 * the hue it is drawn in, in degrees. The three `launch_` fields are null for an object with no launch.
 */
export interface ObjectOutline {
  id: ObjectId;
  name: string;
  kind: Kind;
  x: number;
  y: number;
  z: number;
  width: number;
  height: number;
  depth: number;
  rotation_x: number;
  rotation_y: number;
  rotation_z: number;
  launch_x: number | null;
  launch_y: number | null;
  launch_z: number | null;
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

/** An authored field, as the `set_field` command and the outline name it. */
export type Field =
  | "x"
  | "y"
  | "z"
  | "rotation_x"
  | "rotation_y"
  | "rotation_z"
  | "width"
  | "height"
  | "depth"
  | "launch_x"
  | "launch_y"
  | "launch_z";

/** Three fields of one quantity, which share a unit and the axes they are along or about. */
export interface FieldGroup {
  /** The quantity, which comes before each field's label in its accessible name. */
  name: string;
  /** The heading: the quantity, its unit and its axes. */
  heading: string;
  fields: Field[];
}

/** The launch's group, which the inspector shows only for an object that has one. */
export const LAUNCH: FieldGroup = {
  name: "Launch velocity",
  heading: "Launch velocity (m/s, world axes, set at step 0)",
  fields: ["launch_x", "launch_y", "launch_z"],
};

/** The inspector's groups of fields, in the order it shows them. */
export const GROUPS: FieldGroup[] = [
  { name: "Position", heading: "Position (m, world axes)", fields: ["x", "y", "z"] },
  {
    name: "Rotation",
    heading: "Rotation (degrees, world axes: Z, then X, then Y)",
    fields: ["rotation_x", "rotation_y", "rotation_z"],
  },
  { name: "Size", heading: "Size (m, the object's own axes)", fields: ["width", "height", "depth"] },
  LAUNCH,
];

/** Every field, in the order the inspector shows them. */
export const FIELDS: Field[] = GROUPS.flatMap((group) => group.fields);

/** Each field's label under its group's heading. */
export const LABELS: Record<Field, string> = {
  x: "X",
  y: "Y",
  z: "Z",
  rotation_x: "X",
  rotation_y: "Y",
  rotation_z: "Z",
  width: "Width",
  height: "Height",
  depth: "Depth",
  launch_x: "X",
  launch_y: "Y",
  launch_z: "Z",
};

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
