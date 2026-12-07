import * as React from "react";

export const PRODUCT_NAME = "simplex_mind";

/**
 * Text with every `simplex_mind` in a span that undoes an inherited uppercase: in mono labels and
 * body text the product name stays lowercase even inside an uppercase label (ruling R-D12, memory
 * #375). VT323 display text (the wordmark, card titles, the top bar) is left uppercase and does not
 * use this.
 */
export function keepProductName(text: string): React.ReactNode {
  const parts = text.split(PRODUCT_NAME);
  if (parts.length === 1) return text;
  return parts.flatMap((part, i) => (i === 0 ? [part] : [
    <span key={i} data-product-name="" style={{ textTransform: "none" }}>{PRODUCT_NAME}</span>, part,
  ])).filter((p) => p !== "");
}

/**
 * Text that keeps its own case inside an uppercase label or badge: a case-sensitive path (the
 * watched folder) or a server message that names one. The same undoing span as keepProductName
 * (R-D12), marked data-own-case.
 */
export function keepOwnCase(text: string): React.ReactNode {
  return <span data-own-case="" style={{ textTransform: "none" }}>{text}</span>;
}
