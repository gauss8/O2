// The scene outliner: every object in scene order, the selection marked. Design: docs/design/editor.md.

import type { KeyboardEvent } from "react";
import type { ObjectId, Outline } from "./scene";

interface OutlinerProps {
  /** The scene's outline, or null until the first `scene` event. */
  outline: Outline | null;
  onSelect: (id: ObjectId) => void;
  /** ArrowUp (-1) or ArrowDown (+1): Rust steps from its own selection. */
  onStep: (step: -1 | 1) => void;
}

const optionId = (id: ObjectId): string => `outliner-object-${id}`;

/**
 * A listbox of the objects. It takes the keyboard as one stop; ArrowUp and ArrowDown then ask Rust to move
 * the selection, which comes back with the next `scene` event, so two presses before it does move two rows.
 */
export function Outliner({ outline, onSelect, onStep }: OutlinerProps) {
  if (outline === null) {
    return <p className="quiet">Waiting for the scene.</p>;
  }
  const key = (event: KeyboardEvent<HTMLUListElement>): void => {
    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      event.preventDefault();
      onStep(event.key === "ArrowUp" ? -1 : 1);
    }
  };
  return (
    <ul
      role="listbox"
      aria-label="Scene objects"
      tabIndex={0}
      className="outliner"
      aria-activedescendant={outline.selected === null ? undefined : optionId(outline.selected)}
      onKeyDown={key}
    >
      {outline.objects.map((object) => (
        <li
          key={object.id}
          id={optionId(object.id)}
          role="option"
          aria-selected={object.id === outline.selected}
          className={object.id === outline.selected ? "selected" : undefined}
          onClick={() => onSelect(object.id)}
        >
          <span className="swatch" style={{ background: `hsl(${object.hue} 70% 55%)` }} />
          {object.name}
        </li>
      ))}
    </ul>
  );
}
