import * as React from "react";
/** Radio drawn as a ringed node-dot. */
export interface RadioProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: React.ReactNode;
}
export declare function Radio(props: RadioProps): JSX.Element;
