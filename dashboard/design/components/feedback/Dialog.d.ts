import * as React from "react";
/** Modal plate over a solid paper scrim (no blur). Mono title strip, footer for actions. */
export interface DialogProps {
  open: boolean;
  title: React.ReactNode;
  onClose?: () => void;
  /** Action row, typically Buttons. */
  footer?: React.ReactNode;
  /** Render without the fixed scrim (for previews). @default false */
  inline?: boolean;
  children?: React.ReactNode;
}
export declare function Dialog(props: DialogProps): JSX.Element | null;
