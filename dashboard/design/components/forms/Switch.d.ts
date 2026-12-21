import * as React from "react";
/** Rectangular toggle with a square thumb; on = solid ink track. */
export interface SwitchProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: React.ReactNode;
}
export declare function Switch(props: SwitchProps): JSX.Element;
