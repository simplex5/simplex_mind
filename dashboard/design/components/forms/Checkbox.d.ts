import * as React from "react";
/** 16px square checkbox; checked fills solid ink. */
export interface CheckboxProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: React.ReactNode;
}
export declare function Checkbox(props: CheckboxProps): JSX.Element;
