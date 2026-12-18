// The inspector: the selected object's authored fields, each edit sent to Rust on its own. Design:
// docs/design/editor.md.

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ChangeEvent, RefObject } from "react";
import { invoke } from "@tauri-apps/api/core";
import { FIELDS, LABELS } from "./scene";
import type { Field, ObjectOutline } from "./scene";

interface InspectorProps {
  /** The selected object, or null when nothing is selected. */
  object: ObjectOutline | null;
  /** The number of the last edit Rust applied, from the latest `scene` event. */
  applied: number;
}

/** What the fields share with the inspector, which outlives them. */
interface Sending {
  /** The queue: each edit is sent once the one before it is answered. */
  queue: Promise<void>;
  /** The number of the last edit sent or queued: each edit takes the next. */
  last: number;
}

/**
 * The selected object's fields, or the same fields disabled when nothing is selected. The fields are keyed
 * by the object's id, so a change of selection to another object starts them afresh from Rust's values. The
 * queue of edits and their counter are the inspector's, not the fields', so they outlive a change of
 * selection: every edit is sent after those typed before it, with a higher number than any before it and
 * than any Rust has applied.
 */
export function Inspector({ object, applied }: InspectorProps) {
  const sending = useRef<Sending>({ queue: Promise.resolve(), last: 0 });
  // Rust keeps its applied number across a reload of this page, so the counter starts again from the
  // highest number an event has shown: a new edit's number is then above every edit Rust has applied. A
  // layout effect, so it runs as the event's render commits, before the dev can type again.
  useLayoutEffect(() => {
    sending.current.last = Math.max(sending.current.last, applied);
  }, [applied]);
  return (
    <>
      <h3 className="inspector-title">{object === null ? "Nothing selected" : object.name}</h3>
      {object === null ? (
        <Fields object={null} applied={applied} sending={sending} />
      ) : (
        <Fields key={object.id} object={object} applied={applied} sending={sending} />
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
  hue: object === null ? "" : String(object.hue),
});

interface FieldsProps {
  object: ObjectOutline | null;
  applied: number;
  sending: RefObject<Sending>;
}

/** The value Rust holds once it applies `value` to `field`: an f32, and a hue wrapped into 0..=360. */
function applied(field: Field, value: number): number {
  const single = Math.fround(value);
  if (field !== "hue") {
    return single;
  }
  // Rust's `f32::rem_euclid(360.0)`, each step in f32: the remainder, then 360 added only to a negative one.
  const rest = Math.fround(single % 360);
  return rest < 0 ? Math.fround(rest + 360) : rest;
}

/** The hue slider's right end: 360 would wrap to 0 in Rust and send the thumb back to the left end. */
const SLIDER_MAX = 359;

const NOTHING_WAITING = (): Record<Field, number[]> => ({ x: [], y: [], width: [], height: [], hue: [] });

/**
 * One object's fields. Each edit names the object and its one field, so an edit still in flight when the
 * selection changes cannot carry another object's values.
 *
 * Each field keeps the numbers of the edits it has sent until a `scene` event says Rust has applied them:
 * until then the dev's text stays, whatever the event holds. A send the command refused is never applied,
 * so it stops holding the field once the refusal comes back. With no edit waiting, a field mirrors Rust's
 * value on every `scene` event, unless the dev's own text is still in it: text that is not a number (it was
 * never sent), or a value Rust refused, which keeps its text and its reason in red until that field is
 * accepted or edited again. Text that already names Rust's value, once Rust has applied it, is left as
 * typed, so "1." stays while the dev types "1.5", and "-9" while they type a hue of "-90".
 */
function Fields({ object, applied: appliedNumber, sending }: FieldsProps) {
  const [text, setText] = useState<Record<Field, string>>(() => textOf(object));
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  // Whether the hue field holds text the dev typed, rather than Rust's own value as mirrored or first shown.
  const [hueTyped, setHueTyped] = useState(false);
  // What each field shows, for a refusal to check that the text it refused is still there.
  const shown = useRef<Record<Field, string>>(text);
  // Each field's edits sent or queued that Rust has neither applied nor refused, by number.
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
    if (current.trim() === "" || !Number.isFinite(typed) || applied(field, typed) === Math.fround(rust[field])) {
      return;
    }
    const value = String(rust[field]);
    shown.current = { ...shown.current, [field]: value };
    setText((previous) => ({ ...previous, [field]: value }));
    if (field === "hue") {
      setHueTyped(false);
    }
  };

  // A `scene` event: each field lets go of the edits Rust has applied, then mirrors. `mirror` reads only refs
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
    if (field === "hue") {
      setHueTyped(true);
    }
    note(field, null);
    const parsed = Number(value);
    if (value.trim() === "" || !Number.isFinite(parsed)) {
      return;
    }
    const id = object.id;
    const shared = sending.current;
    shared.last += 1;
    const number = shared.last;
    waiting.current[field] = [...waiting.current[field], number];
    shared.queue = shared.queue.then(async () => {
      try {
        await invoke("set_field", { id, field, value: parsed, number });
        if (shown.current[field] === value) {
          note(field, null);
        }
      } catch (cause) {
        // A refused edit is never applied, so it stops holding the field.
        waiting.current[field] = waiting.current[field].filter((other) => other !== number);
        if (shown.current[field] === value) {
          note(field, `${LABELS[field]} ${value} was not applied: ${String(cause)}`);
        }
        mirror(field);
      }
    });
  };

  // The slider shows a typed hue as Rust would hold it, wrapped into 0..=360, so its thumb and its arrow keys
  // start from the colour shown. Rust's own value is shown as Rust holds it, never wrapped again.
  const typedHue = hueTyped && text.hue.trim() !== "" ? applied("hue", Number(text.hue)) : NaN;
  const heldHue = Number.isFinite(typedHue) ? typedHue : (object?.hue ?? 0);
  // Clamped to the slider's range: a held hue of 360 (from a tiny negative one) sits at its right end.
  const sliderHue = Math.min(heldHue, SLIDER_MAX);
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
      <label className="row">
        <span />
        <input
          type="range"
          aria-label="Hue slider"
          min="0"
          max={SLIDER_MAX}
          step="1"
          value={sliderHue}
          disabled={disabled}
          onChange={edit("hue")}
        />
      </label>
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
