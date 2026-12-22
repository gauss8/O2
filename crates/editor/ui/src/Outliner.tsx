// The scene outliner: every object in the authored order, the selection marked, and the controls that add,
// copy, delete, rename and reorder objects. Design: docs/design/editor.md.

import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import type { Kind, ObjectId, Outline } from "./scene";

interface OutlinerProps {
  /** The scene's outline, or null until the first `scene` event. */
  outline: Outline | null;
  onSelect: (id: ObjectId) => void;
  /** ArrowUp (-1) or ArrowDown (+1): Rust steps from its own selection. */
  onStep: (step: -1 | 1) => void;
  /** Sends one numbered change to the scene: its command, and the command's arguments but the number. */
  onChange: (command: string, args: Record<string, unknown>) => void;
  /**
   * Whether the scene has answered every change sent so far, in this same `outline`. While it has not, the
   * scene's selection may be another object than the one shown. Asked when a control is used, not at render.
   */
  sceneAnswered: () => boolean;
  /** Whether the outliner's panel is shown: a collapsed panel keeps the outliner mounted, hidden. */
  shown: boolean;
}

/** The row whose name is being edited, and the text typed so far. */
interface Renaming {
  id: ObjectId;
  text: string;
}

const optionId = (id: ObjectId): string => `outliner-object-${id}`;

/**
 * The controls over a listbox of the objects. Every control is disabled until the first `scene` event, and
 * the four that act on the selection while nothing is selected. Nothing here changes the list: each control
 * asks Rust, and the list is what the next `scene` event says.
 *
 * The four, Delete, F2 and a rename's Enter do nothing while the scene has yet to answer a change: the press
 * is dropped, and a rename's field stays open with its text. The buttons are not disabled meanwhile, since a
 * disabled button loses the keyboard.
 *
 * The listbox takes the keyboard as one stop. ArrowUp and ArrowDown ask Rust to move the selection, so two
 * presses before the next event move two rows; Delete deletes the selection; F2, or a double click on a row,
 * opens that row's name in a field. While the field is open its keys stop at it: Enter sends the name, unless
 * it is empty or unchanged, and Escape or leaving the field keeps the old one.
 */
export function Outliner({ outline, onSelect, onStep, onChange, sceneAnswered, shown }: OutlinerProps) {
  const [renaming, setRenaming] = useState<Renaming | null>(null);
  const list = useRef<HTMLUListElement | null>(null);
  const controls = useRef<HTMLDivElement | null>(null);
  const selected = outline?.selected ?? null;
  // The field stays open only while the scene still holds its object.
  const renamed = outline?.objects.find((object) => object.id === renaming?.id);
  const open = renaming !== null && renamed !== undefined ? renaming : null;

  // The list is longer than its panel once the scene holds many objects, so a selection that moves, by an
  // arrow key or a click in the viewport, brings its row into view: below the controls, which stay at the
  // panel's top, whatever their height as they wrap. A hidden panel has no row to show until it is restored.
  useEffect(() => {
    const row = selected === null ? null : document.getElementById(optionId(selected));
    if (row !== null && shown) {
      row.style.scrollMarginTop = `${controls.current?.offsetHeight ?? 0}px`;
      row.scrollIntoView({ block: "nearest" });
    }
  }, [selected, shown]);

  const add = (kind: Kind) => (): void => onChange("add_object", { kind });
  const onSelected =
    (command: string, args: Record<string, unknown> = {}) =>
    (): void => {
      if (selected !== null && sceneAnswered()) {
        onChange(command, { id: selected, ...args });
      }
    };
  const rename = (id: ObjectId): void => {
    const object = outline?.objects.find((other) => other.id === id);
    if (object !== undefined) {
      setRenaming({ id, text: object.name });
    }
  };
  // Closes the field and gives the list the keyboard back, so the arrow keys go on from the same row.
  const close = (): void => {
    setRenaming(null);
    list.current?.focus();
  };
  const fieldKey = (event: KeyboardEvent<HTMLInputElement>): void => {
    event.stopPropagation();
    if (event.key === "Escape") {
      close();
    } else if (event.key === "Enter" && open !== null && renamed !== undefined) {
      if (open.text !== "" && open.text !== renamed.name) {
        if (!sceneAnswered()) {
          return;
        }
        onChange("rename_object", { id: open.id, name: open.text });
      }
      close();
    }
  };
  const listKey = (event: KeyboardEvent<HTMLUListElement>): void => {
    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      event.preventDefault();
      onStep(event.key === "ArrowUp" ? -1 : 1);
    } else if (event.key === "Delete" && selected !== null) {
      event.preventDefault();
      if (sceneAnswered()) {
        onChange("delete_object", { id: selected });
      }
    } else if (event.key === "F2" && selected !== null) {
      event.preventDefault();
      if (sceneAnswered()) {
        rename(selected);
      }
    }
  };

  const nothing = selected === null;
  return (
    <>
      <div ref={controls} role="toolbar" aria-label="Scene objects' controls" className="outliner-controls">
        <button type="button" disabled={outline === null} onClick={add("brick")}>
          Add brick
        </button>
        <button type="button" disabled={outline === null} onClick={add("ball")}>
          Add ball
        </button>
        <button type="button" disabled={nothing} onClick={onSelected("duplicate_object")}>
          Duplicate
        </button>
        <button type="button" disabled={nothing} onClick={onSelected("delete_object")}>
          Delete
        </button>
        <button type="button" disabled={nothing} onClick={onSelected("move_object", { step: -1 })}>
          Move up
        </button>
        <button type="button" disabled={nothing} onClick={onSelected("move_object", { step: 1 })}>
          Move down
        </button>
      </div>
      {outline === null ? (
        <p className="quiet">Waiting for the scene.</p>
      ) : (
        <ul
          ref={list}
          role="listbox"
          aria-label="Scene objects"
          tabIndex={0}
          className="outliner"
          aria-activedescendant={selected === null ? undefined : optionId(selected)}
          onKeyDown={listKey}
        >
          {outline.objects.map((object) => (
            <li
              key={object.id}
              id={optionId(object.id)}
              role="option"
              aria-selected={object.id === selected}
              className={object.id === selected ? "selected" : undefined}
              onClick={() => onSelect(object.id)}
              // Not held for the scene's answer: it names the row under the pointer, and its own two clicks
              // have just sent two selections.
              onDoubleClick={() => rename(object.id)}
            >
              <span
                className={object.kind === "ball" ? "swatch ball" : "swatch"}
                style={{ background: `hsl(${object.hue} 70% 55%)` }}
              />
              {open?.id === object.id ? (
                <input
                  type="text"
                  className="rename"
                  aria-label={`Name of ${object.name}`}
                  value={open.text}
                  autoFocus
                  onFocus={(event) => event.target.select()}
                  onChange={(event) => setRenaming({ id: object.id, text: event.target.value })}
                  onKeyDown={fieldKey}
                  onBlur={() => setRenaming(null)}
                  onClick={(event) => event.stopPropagation()}
                  onDoubleClick={(event) => event.stopPropagation()}
                />
              ) : (
                object.name
              )}
            </li>
          ))}
        </ul>
      )}
      {outline !== null && outline.objects.length === 0 ? (
        <p className="quiet">The scene holds no object. Add a brick or a ball.</p>
      ) : null}
    </>
  );
}
