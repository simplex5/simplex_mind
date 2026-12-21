import * as React from "react";
import "./Card.css";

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

export function Card({ label, labelRight, titleBlock, quiet = false, padded = true, children, className = "", ...rest }: CardProps) {
  return (
    <div className={`spx-card ${quiet ? "spx-card--quiet" : ""} ${className}`} {...rest}>
      {label && <div className="spx-card__label"><span>{label}</span>{labelRight && <span>{labelRight}</span>}</div>}
      {padded ? <div className="spx-card__body">{children}</div> : children}
      {titleBlock && <div className="spx-card__tb"><div>{titleBlock.left}</div><div>{titleBlock.right}</div></div>}
    </div>
  );
}
