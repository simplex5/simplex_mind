import * as React from "react";
import { useToast } from "./toast";

export const COPY_FAILED = "Copy failed";

/**
 * Put `text` on the clipboard and say how it went. Resolves true only once the browser confirms the
 * write; a missing clipboard API (an insecure origin) or a refused write (an unfocused page, a denied
 * permission) gives false.
 */
export async function writeClipboard(text: string): Promise<boolean> {
  try {
    if (!navigator.clipboard) return false;
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/**
 * Put `html` (for a rich-text editor's paste) and `text` (for a plain one) on the clipboard together.
 * Without ClipboardItem (an older browser) it writes the text alone. True only once the write is confirmed.
 */
export async function writeClipboardRich(html: string, text: string): Promise<boolean> {
  try {
    if (!navigator.clipboard) return false;
    if (typeof ClipboardItem === "undefined" || !navigator.clipboard.write) return await writeClipboard(text);
    await navigator.clipboard.write([new ClipboardItem({
      "text/html": new Blob([html], { type: "text/html" }),
      "text/plain": new Blob([text], { type: "text/plain" }),
    })]);
    return true;
  } catch {
    return false;
  }
}

/** useCopy for a rich copy: `copyRich(html, text, "Devlog copied")`. */
export function useCopyRich(): (html: string, text: string, copied: string) => Promise<boolean> {
  const toast = useToast();
  return React.useCallback(async (html: string, text: string, copied: string) => {
    const ok = await writeClipboardRich(html, text);
    toast(ok ? copied : COPY_FAILED, ok ? "info" : "danger");
    return ok;
  }, [toast]);
}

/**
 * The one copy action every copy button uses: `copy(text, "Command copied")` toasts the success
 * text only after the write is confirmed, and a danger toast `Copy failed` otherwise, so the user
 * never pastes an older clipboard believing it holds this text.
 */
export function useCopy(): (text: string, copied: string) => Promise<boolean> {
  const toast = useToast();
  return React.useCallback(async (text: string, copied: string) => {
    const ok = await writeClipboard(text);
    toast(ok ? copied : COPY_FAILED, ok ? "info" : "danger");
    return ok;
  }, [toast]);
}
