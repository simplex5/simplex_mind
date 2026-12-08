import { useEffect, useState } from "react";
import { ApiError, apiGetBlob } from "../api";

export interface CaptureImage {
  /** An object URL for the image, or null while it loads (or when it failed). */
  url: string | null;
  error: ApiError | null;
}

/** The address of a capture's stored image (an /api route: it needs the token header). */
export function captureImagePath(id: string): string {
  return "/api/captures/" + encodeURIComponent(id) + "/image";
}

/**
 * A capture's image for an <img src>. The image is an /api route, so it needs the X-SM-Token header
 * a plain <img src> cannot send (ruling R-D8): it is fetched with the token as a Blob and shown
 * through URL.createObjectURL. The URL is revoked when the id changes or the component unmounts.
 */
export function useCaptureImage(id: string | null): CaptureImage {
  const [state, setState] = useState<CaptureImage & { id: string | null }>({ id: null, url: null, error: null });
  useEffect(() => {
    if (id === null) return undefined;
    let cancelled = false;
    let url: string | null = null;
    apiGetBlob(captureImagePath(id)).then(
      (blob) => {
        if (cancelled) return;
        url = URL.createObjectURL(blob);
        setState({ id, url, error: null });
      },
      (err: unknown) => {
        if (!cancelled) setState({ id, url: null, error: err instanceof ApiError ? err : new ApiError(0, String(err)) });
      },
    );
    return () => {
      cancelled = true;
      if (url !== null) URL.revokeObjectURL(url);
    };
  }, [id]);
  return state.id === id ? { url: state.url, error: state.error } : { url: null, error: null };
}
