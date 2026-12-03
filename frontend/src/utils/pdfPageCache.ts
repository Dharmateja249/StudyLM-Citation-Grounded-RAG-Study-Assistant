/**
 * Tenant-isolated bounded in-memory cache for rendered PDF page Blobs.
 * Cleared automatically on workspaceStore.reset() / auth session transitions.
 */

const MAX_CACHED_PAGES = 30;
const pageBlobCache = new Map<string, Blob>();

export function buildPdfPageCacheKey(sourceId: string, pageNumber: number, dpi: number): string {
  return `${sourceId}:${pageNumber}:${dpi}`;
}

export function getCachedPdfPageBlob(key: string): Blob | undefined {
  const existing = pageBlobCache.get(key);
  if (!existing) return undefined;
  // Refresh LRU order
  pageBlobCache.delete(key);
  pageBlobCache.set(key, existing);
  return existing;
}

export function setCachedPdfPageBlob(key: string, blob: Blob): void {
  if (pageBlobCache.has(key)) {
    pageBlobCache.delete(key);
  } else if (pageBlobCache.size >= MAX_CACHED_PAGES) {
    const oldestKey = pageBlobCache.keys().next().value;
    if (oldestKey !== undefined) {
      pageBlobCache.delete(oldestKey);
    }
  }
  pageBlobCache.set(key, blob);
}

export function clearPdfPageCache(): void {
  pageBlobCache.clear();
}
