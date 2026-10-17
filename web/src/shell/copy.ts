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
