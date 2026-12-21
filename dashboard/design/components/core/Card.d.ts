import * as React from "react";
/**
 * White drafting plate: 1.5px ink border, square corners, hard offset shadow. Optional mono label strip and blueprint title-block footer.
 * @startingPoint section="Core" subtitle="Drafting-plate card with label strip & title block" viewport="700x260"
 */
export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Mono uppercase strip above the body. */
  label?: React.ReactNode;
  /** Right-aligned content in the label strip (e.g. a Badge). */
  labelRight?: React.ReactNode;
  /** Blueprint-style footer table. */
  titleBlock?: { left: React.ReactNode; right: React.ReactNode };
  /** Hairline border, no shadow. @default false */
  quiet?: boolean;
  /** Wrap children in 16px padding. @default true */
  padded?: boolean;
  children?: React.ReactNode;
}
export declare function Card(props: CardProps): JSX.Element;
