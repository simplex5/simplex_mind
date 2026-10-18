import * as React from "react";
import "./Input.css"; // shares .spx-field label/hint styles
import "./Select.css";
import { RequiredMark } from "./Input";

/** A {value,label} pair; with `disabled` it is shown but cannot be chosen, `title` says why. */
export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
  title?: string;
}

/** A named group of options, drawn as an `<optgroup>` in its place among the options. */
export interface SelectGroup {
  group: string;
  options: (string | SelectOption)[];
}

/** Native select styled as a mono drafting field. */
export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: React.ReactNode;
  hint?: React.ReactNode;
  /** Error message under the field, in place of the hint; also paints the border --danger. */
  error?: React.ReactNode;
  /** A star after the label (read as "(required)") and aria-required, as Input's. */
  required?: boolean;
  /** Strings, {value,label} pairs, or groups of them (an optgroup), in the order given. */
  options?: (string | SelectOption | SelectGroup)[];
  /** A 28 px box with tighter padding, for a narrow head (a Board column's sort). */
  compact?: boolean;
}

function optionOf(o: string | SelectOption) {
  return typeof o === "string" ? <option key={o} value={o}>{o}</option> : <option key={o.value} value={o.value} disabled={o.disabled} title={o.title}>{o.label}</option>;
}

export function Select({ label, hint, error, required = false, options = [], disabled, compact = false, style, className = "", ...rest }: SelectProps) {
  return (
    <label className={`spx-field ${className}`} style={style}>
      {label && <span className="spx-field__label">{label}{required && <RequiredMark />}</span>}
      <span className={`spx-select ${error ? "spx-select--error" : ""} ${disabled ? "spx-select--disabled" : ""} ${compact ? "spx-select--compact" : ""}`}>
        <select disabled={disabled} aria-required={required || undefined} {...rest}>
          {options.map((o) => typeof o !== "string" && "group" in o
            ? <optgroup key={"group:" + o.group} label={o.group}>{o.options.map(optionOf)}</optgroup>
            : optionOf(o))}
        </select>
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5"><path d="M2.5 4.5 6 8l3.5-3.5"/></svg>
      </span>
      {error ? <span className="spx-field__hint spx-field__hint--error">{error}</span> : hint ? <span className="spx-field__hint">{hint}</span> : null}
    </label>
  );
}
