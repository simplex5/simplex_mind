import * as React from "react";
/** Square icon-only button; pass a 16–20px icon as children and always set `label`. */
export interface IconButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  /** Accessible name (required). */
  label: string;
  /** @default "outline" */
  variant?: "outline" | "ghost";
  /** @default "md" */
  size?: "sm" | "md" | "lg";
  children?: React.ReactNode;
}
export declare function IconButton(props: IconButtonProps): JSX.Element;
