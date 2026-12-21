import * as React from "react";
/**
 * Drafting-plate button: mono uppercase label, square corners, hard offset shadow. Hover lifts, press lands.
 * @startingPoint section="Core" subtitle="Primary, secondary, ghost & danger buttons" viewport="700x220"
 */
export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  /** Visual style. @default "primary" */
  variant?: "primary" | "secondary" | "ghost" | "danger";
  /** @default "md" */
  size?: "sm" | "md" | "lg";
  /** Optional leading icon element (16px, stroke 1.5) */
  icon?: React.ReactNode;
  children?: React.ReactNode;
}
export declare function Button(props: ButtonProps): JSX.Element;
