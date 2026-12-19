// The inspector: the selected object's authored fields, each edit sent to Rust on its own. Design:
// docs/design/editor.md.

import { useEffect, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import { FIELDS, LABELS } from "./scene";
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

const textOf = (object: ObjectOutline | null): Record<Field, string> => ({
  x: object === null ? "" : String(object.x),
  y: object === null ? "" : String(object.y),
  width: object === null ? "" : String(object.width),
  height: object === null ? "" : String(object.height),
});

interface FieldsProps {
  object: ObjectOutline | null;
  applied: number;
  change: SendChange;
}

/** The value Rust holds, and reports back, once it applies `value` to a field: an f32. */
const held = (value: number): number => Math.fround(value);

const NOTHING_WAITING = (): Record<Field, number[]> => ({ x: [], y: [], width: [], height: [] });

/**
 * One object's fields. Each edit names the object and its one field, so an edit still in flight when the
 * selection changes cannot carry another object's values.
 *
 * Each field keeps the numbers of the edits it has sent until a `scene` event says Rust has noted them:
 * until then the dev's text stays, whatever the event holds. A send the command refused never reaches the
 * scene, so it stops holding the field once the refusal comes back. With no edit waiting, a field mirrors
 * Rust's value on every `scene` event, unless the dev's own text is still in it: text that is not a number
 * (it was never sent), or a value Rust refused, which keeps its text and its reason in red until that field
 * is accepted or edited again. Text that already names Rust's value, once Rust has applied it, is left as
 * typed, so "1." stays while the dev types "1.5". A ball has one size, so an edit of its width changes the
 * height Rust reports, which the height field then mirrors, and the other way round.
 */
function Fields({ object, applied: appliedNumber, change }: FieldsProps) {
  const [text, setText] = useState<Record<Field, string>>(() => textOf(object));
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  // What each field shows, for a refusal to check that the text it refused is still there.
  const shown = useRef<Record<Field, string>>(text);
  // Each field's edits sent or queued that Rust has not noted and the command has not refused, by number.
  const waiting = useRef<Record<Field, number[]>>(NOTHING_WAITING());
  // The fields whose shown text Rust refused.
  const refused = useRef<Partial<Record<Field, boolean>>>({});
  // Rust's values from the latest `scene` event.
  const latest = useRef<ObjectOutline | null>(object);
  const disabled = object === null;

  /** Shows Rust's value in `field`, unless an edit is waiting or the dev's own text is still in it. */
  const mirror = (field: Field): void => {
    const rust = latest.current;
    const current = shown.current[field];
    const typed = Number(current);
    if (rust === null || waiting.current[field].length > 0 || refused.current[field] === true) {
      return;
    }
    if (current.trim() === "" || !Number.isFinite(typed) || held(typed) === Math.fround(rust[field])) {
      return;
    }
    const value = String(rust[field]);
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
    const parsed = Number(value);
    if (value.trim() === "" || !Number.isFinite(parsed)) {
      return;
    }
    const { number, answered } = change("set_field", { id: object.id, field, value: parsed });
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
          note(field, `${LABELS[field]} ${value} was not applied: ${String(cause)}`);
        }
        mirror(field);
      },
    );
  };

  return (
    <div className="fields">
      {/* Text fields, not number fields, so every key typed shows in the field, which the typing step of
          the repeatable check in docs/design/editor.md looks for. Text that is not a number is kept and not
          sent. */}
      {FIELDS.map((field) => (
        <label key={field} className="row">
          <span>{LABELS[field]}</span>
          <input
            type="text"
            inputMode="decimal"
            value={text[field]}
            disabled={disabled}
            aria-invalid={errors[field] !== undefined}
            onChange={edit(field)}
          />
        </label>
      ))}
      {FIELDS.map((field) =>
        errors[field] === undefined ? null : (
          <div key={field} className="error" role="alert">
            {errors[field]}
          </div>
        ),
      )}
    </div>
  );
}
