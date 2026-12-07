import * as React from "react";
import "./IconButton.css";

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

export function IconButton({ variant = "outline", size = "md", label, children, className = "", ...rest }: IconButtonProps) {
  return <button aria-label={label} title={label} className={`spx-iconbtn ${variant === "ghost" ? "spx-iconbtn--ghost" : ""} spx-iconbtn--${size} ${className}`} {...rest}>{children}</button>;
}
