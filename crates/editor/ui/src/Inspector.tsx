// The inspector: the selected object's authored fields, each edit sent to Rust on its own. Design:
// docs/design/editor.md.

import { useEffect, useId, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import { FIELDS, GROUPS, LABELS, LAUNCH } from "./scene";
import type { Field, ObjectOutline, SendChange } from "./scene";

interface InspectorProps {
  /** The selected object, or null when nothing is selected. */
  object: ObjectOutline | null;
  /** The number of the last change Rust noted, from the latest `scene` event. */
  applied: number;
  /** Sends one numbered change: the workspace's, so an edit queues behind every change sent before it. */
  change: SendChange;
}

/**
 * The selected object's fields, or the same fields disabled when nothing is selected. The fields are keyed
 * by the object's id, so a change of selection to another object starts them afresh from Rust's values. The
 * queue of changes and their counter are the workspace's, not the fields', so they outlive a change of
 * selection: every edit is sent after the changes made before it, with a higher number than any before it
 * and than any Rust has noted.
 */
export function Inspector({ object, applied, change }: InspectorProps) {
  return (
    <>
      <h3 className="inspector-title">{object === null ? "Nothing selected" : object.name}</h3>
      {object === null ? (
        <Fields object={null} applied={applied} change={change} />
      ) : (
        <Fields key={object.id} object={object} applied={applied} change={change} />
      )}
      <p className="quiet">
        Viewport: a left click selects and gives it the keyboard, then W A S D pan and Tab hands the keyboard
        back. Hold the right button and move to pan; Escape or the button's release lets go. The wheel zooms.
      </p>
    </>
  );
}

/** One value for each field. */
const forEachField = <T,>(make: (field: Field) => T): Record<Field, T> =>
  Object.fromEntries(FIELDS.map((field) => [field, make(field)])) as Record<Field, T>;

/** The text of Rust's value in `field`: empty with no object, and for a launch the object does not have. */
const textOf = (object: ObjectOutline | null, field: Field): string => {
  const value = object === null ? null : object[field];
  return value === null ? "" : String(value);
};

interface FieldsProps {
  object: ObjectOutline | null;
  applied: number;
  change: SendChange;
}

/** Half the 0.1 degree Rust rounds an angle to, and a hair for the f32 it is held in. */
const ANGLE_ROUNDING = 0.05 + 1e-4;

/**
 * Whether `text` names `rust`, the value Rust holds in `field`. Rust holds an f32, so a number names the value it
 * rounds to. An angle Rust also rounds to 0.1 degree, and it writes half a turn as 180 alone, so there a number
 * names the angle it is within the rounding of, whole turns apart or not.
 */
const names = (field: Field, text: string, rust: number): boolean => {
  const typed = Number(text);
  if (text.trim() === "" || !Number.isFinite(typed)) {
    return false;
  }
  if (field === "rotation_x" || field === "rotation_y" || field === "rotation_z") {
    const apart = Math.abs(typed - rust) % 360;
    return Math.min(apart, 360 - apart) <= ANGLE_ROUNDING;
  }
  return Math.fround(typed) === Math.fround(rust);
};

/**
 * One object's fields. Each edit names the object and its one field, so an edit still in flight when the
 * selection changes cannot carry another object's values.
 *
 * Rust alone judges what is typed: each edit's text is sent as it stands, whether or not it is a number.
 *
 * Each field keeps the numbers of the edits it has sent until a `scene` event says Rust has noted them:
 * until then the dev's text stays, whatever the event holds. A send the command refused never reaches the
 * scene, so it stops holding the field once the refusal comes back; its text and the reason, in red under the
 * field, then stay until that field is edited again. With no edit waiting and no refusal, a field mirrors Rust's
 * value on every `scene` event, and as it loses the keyboard. While it has the keyboard, text that already names
 * Rust's value is left as typed, so "1." stays while the dev types "1.5", and "12.04" while Rust holds 12
 * degrees. A ball has one size, so an edit of its width changes the height and depth Rust reports, which those
 * fields then mirror, and so for the other two.
 */
function Fields({ object, applied: appliedNumber, change }: FieldsProps) {
  const [text, setText] = useState<Record<Field, string>>(() =>
    forEachField((field) => textOf(object, field)),
  );
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  // What each field shows, for a refusal to check that the text it refused is still there.
  const shown = useRef<Record<Field, string>>(text);
  // Each field's edits sent or queued that Rust has not noted and the command has not refused, by number.
  const waiting = useRef<Record<Field, number[]>>(forEachField(() => []));
  // The fields whose shown text Rust refused.
  const refused = useRef<Partial<Record<Field, boolean>>>({});
  // Rust's values from the latest `scene` event.
  const latest = useRef<ObjectOutline | null>(object);
  // The field that has the keyboard, if one does.
  const focused = useRef<Field | null>(null);
  const idPrefix = useId();
  const disabled = object === null;

  /**
   * Shows Rust's value in `field`, unless an edit is waiting, a refusal is showing, or the dev is still typing
   * text that names the value.
   */
  const mirror = (field: Field): void => {
    const rust = latest.current === null ? null : latest.current[field];
    if (rust === null || waiting.current[field].length > 0 || refused.current[field] === true) {
      return;
    }
    if (focused.current === field && names(field, shown.current[field], rust)) {
      return;
    }
    const value = String(rust);
    shown.current = { ...shown.current, [field]: value };
    setText((previous) => ({ ...previous, [field]: value }));
  };

  // A `scene` event: each field lets go of the edits Rust has noted, then mirrors. `mirror` reads only refs
  // and a state setter, so the new object and number are all this runs on.
  useEffect(() => {
    latest.current = object;
    for (const field of FIELDS) {
      waiting.current[field] = waiting.current[field].filter((number) => number > appliedNumber);
      mirror(field);
    }
  }, [object, appliedNumber]);

  const note = (field: Field, error: string | null): void => {
    refused.current = { ...refused.current, [field]: error !== null };
    setErrors((previous) => {
      const next = { ...previous };
      if (error === null) {
        delete next[field];
      } else {
        next[field] = error;
      }
      return next;
    });
  };

  const edit = (field: Field) => (event: ChangeEvent<HTMLInputElement>) => {
    if (object === null) {
      return;
    }
    const value = event.target.value;
    setText((previous) => ({ ...previous, [field]: value }));
    shown.current = { ...shown.current, [field]: value };
    note(field, null);
    const { number, answered } = change("set_field", { id: object.id, field, text: value });
    waiting.current[field] = [...waiting.current[field], number];
    answered.then(
      () => {
        if (shown.current[field] === value) {
          note(field, null);
        }
      },
      (cause: unknown) => {
        // A refused edit never reaches the scene, so it stops holding the field.
        waiting.current[field] = waiting.current[field].filter((other) => other !== number);
        if (shown.current[field] === value) {
          note(field, `"${value}" was not applied: ${String(cause)}`);
        }
        mirror(field);
      },
    );
  };

  const blur = (field: Field) => (): void => {
    focused.current = null;
    mirror(field);
  };

  const groups = GROUPS.filter((group) => group !== LAUNCH || (object !== null && object.launch_x !== null));
  return (
    <div className="fields">
      {/* Text fields, not number fields, so every key typed shows in the field, which the typing step of
          the repeatable check in docs/design/editor.md looks for, and reaches Rust as it was typed. */}
      {groups.map((group) => (
        <fieldset key={group.name}>
          <legend>{group.heading}</legend>
          {group.fields.map((field) => {
            const error = errors[field];
            const errorId = `${idPrefix}-${field}`;
            return (
              <div key={field} className="field">
                <label className="row">
                  <span>{LABELS[field]}</span>
                  <input
                    type="text"
                    inputMode="decimal"
                    aria-label={`${group.name} ${LABELS[field]}`}
                    value={text[field]}
                    disabled={disabled}
                    aria-invalid={error !== undefined}
                    aria-describedby={error === undefined ? undefined : errorId}
                    onChange={edit(field)}
                    onFocus={() => {
                      focused.current = field;
                    }}
                    onBlur={blur(field)}
                  />
                </label>
                {error === undefined ? null : (
                  <div id={errorId} className="error" role="alert">
                    {error}
                  </div>
                )}
              </div>
            );
          })}
        </fieldset>
      ))}
    </div>
  );
}
