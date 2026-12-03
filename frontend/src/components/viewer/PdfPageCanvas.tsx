'use client';

import React, { useState, useEffect, useRef } from 'react';
import { BboxHighlightOverlay } from './BboxHighlightOverlay';
import { ViewportDimensions } from '@/utils/coordinateMath';
import {
  buildPdfPageCacheKey,
  getCachedPdfPageBlob,
  setCachedPdfPageBlob,
} from '@/utils/pdfPageCache';
import { useAuthStore } from '@/stores/authStore';

const RENDER_DPI = 120;

export interface PdfPageCanvasProps {
  sourceId?: string;
  pageNumber: number;
  currentPage?: number;
  isCurrent?: boolean;
  viewport?: ViewportDimensions;
  rotation?: number;
  bboxes?: number[][];
  isActive?: boolean;
  quote?: string;
  className?: string;
}

export function PdfPageCanvas({
  sourceId,
  pageNumber,
  currentPage,
  isCurrent = false,
  viewport = { width: 800, height: 1100 },
  rotation = 0,
  bboxes,
  isActive = false,
  quote,
  className = '',
}: PdfPageCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const shouldBeVisible =
    isActive ||
    isCurrent ||
    (currentPage !== undefined && Math.abs(pageNumber - currentPage) <= 1);
  const [isVisible, setIsVisible] = useState(shouldBeVisible);

  const normalizedRot = ((rotation % 360) + 360) % 360;
  const isQuarterTurn = normalizedRot === 90 || normalizedRot === 270;
  const effectiveViewport = isQuarterTurn
    ? { width: viewport.height, height: viewport.width }
    : viewport;

  useEffect(() => {
    if (shouldBeVisible) {
      setIsVisible(true);
    }
  }, [shouldBeVisible]);

  // 1. IntersectionObserver for lazy loading pages when scrolled into view
  useEffect(() => {
    if (isVisible) return;

    const el = containerRef.current;
    if (!el || typeof IntersectionObserver === 'undefined') {
      setIsVisible(true);
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        const [entry] = entries;
        if (entry.isIntersecting) {
          setIsVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: '250px 0px' }
    );

    observer.observe(el);
    return () => {
      observer.disconnect();
    };
  }, [isVisible]);

  // 2. Render Canvas when visible using Authorization header (no JWT query string, single render path)
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    let isCancelled = false;
    let retryTimeout: NodeJS.Timeout | null = null;
    let retryCount = 0;
    let objectUrl: string | null = null;
    const abortController = typeof AbortController !== 'undefined' ? new AbortController() : null;

    const drawRotatedOrPlainImage = (ctx: CanvasRenderingContext2D, img: HTMLImageElement) => {
      ctx.clearRect(0, 0, effectiveViewport.width, effectiveViewport.height);
      if (normalizedRot === 0) {
        ctx.drawImage(img, 0, 0, effectiveViewport.width, effectiveViewport.height);
        return;
      }
      ctx.save();
      ctx.translate(effectiveViewport.width / 2, effectiveViewport.height / 2);
      ctx.rotate((normalizedRot * Math.PI) / 180);
      ctx.drawImage(img, -viewport.width / 2, -viewport.height / 2, viewport.width, viewport.height);
      ctx.restore();
    };

    try {
      const ctx = canvas.getContext('2d');
      if (ctx) {
        // Render crisp white background
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, effectiveViewport.width, effectiveViewport.height);

        // Render subtle guide watermark as initial placeholder
        ctx.strokeStyle = '#f1f5f9';
        ctx.lineWidth = 1;
        for (let y = 60; y < effectiveViewport.height - 40; y += 32) {
          ctx.beginPath();
          ctx.moveTo(60, y);
          ctx.lineTo(effectiveViewport.width - 60, y);
          ctx.stroke();
        }

        ctx.fillStyle = '#94a3b8';
        ctx.font = '13px sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText(`Loading page ${pageNumber}...`, effectiveViewport.width / 2, effectiveViewport.height / 2);

        if (isVisible && sourceId && typeof window !== 'undefined' && typeof Image !== 'undefined') {
          const token =
            useAuthStore.getState().token ||
            (typeof window !== 'undefined' ? localStorage.getItem('studylm_auth_token') : null) ||
            '';

          const drawFallbackText = () => {
            ctx.fillStyle = '#ffffff';
            ctx.fillRect(0, 0, effectiveViewport.width, effectiveViewport.height);
            ctx.fillStyle = '#94a3b8';
            ctx.font = '14px sans-serif';
            ctx.textAlign = 'center';
            ctx.fillText(`Page ${pageNumber} Preview`, effectiveViewport.width / 2, effectiveViewport.height / 2);
          };

          const drawBlobOnCanvas = (blob: Blob) => {
            if (isCancelled) return;
            if (typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function') {
              objectUrl = URL.createObjectURL(blob);
              const img = new Image();
              img.onload = () => {
                if (!isCancelled) {
                  drawRotatedOrPlainImage(ctx, img);
                }
                if (objectUrl) {
                  URL.revokeObjectURL(objectUrl);
                  objectUrl = null;
                }
              };
              img.onerror = () => {
                if (objectUrl) {
                  URL.revokeObjectURL(objectUrl);
                  objectUrl = null;
                }
                if (!isCancelled) drawFallbackText();
              };
              img.src = objectUrl;
            }
          };

          const cacheKey = buildPdfPageCacheKey(sourceId, pageNumber, RENDER_DPI);
          const cachedBlob = getCachedPdfPageBlob(cacheKey);
          if (cachedBlob) {
            drawBlobOnCanvas(cachedBlob);
          } else {
            const loadImage = async () => {
              try {
                const headers: Record<string, string> = {};
                if (token) {
                  headers['Authorization'] = `Bearer ${token}`;
                }
                const res = await fetch(
                  `/api/sources/${sourceId}/pages/${pageNumber}/render?dpi=${RENDER_DPI}`,
                  {
                    headers,
                    signal: abortController?.signal,
                  }
                );
                if (!res.ok) {
                  throw new Error(`HTTP ${res.status}`);
                }
                const blob = await res.blob();
                setCachedPdfPageBlob(cacheKey, blob);
                drawBlobOnCanvas(blob);
              } catch {
                if (isCancelled) return;
                if (retryCount < 2 && token) {
                  retryCount++;
                  retryTimeout = setTimeout(() => {
                    void loadImage();
                  }, 800 * retryCount);
                  return;
                }
                drawFallbackText();
              }
            };

            void loadImage();
          }
        }
      }
    } catch {
      // JSDOM / headless canvas guard
    }

    return () => {
      isCancelled = true;
      abortController?.abort();
      if (retryTimeout) clearTimeout(retryTimeout);
      if (objectUrl && typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [isVisible, sourceId, pageNumber, viewport.width, viewport.height, effectiveViewport.width, effectiveViewport.height, normalizedRot]);

  return (
    <div
      ref={containerRef}
      id={`pdf-page-${pageNumber}`}
      data-testid={`pdf-page-${pageNumber}`}
      data-page-number={pageNumber}
      className={`pdf-page-container relative mx-auto my-4 bg-white dark:bg-zinc-900 border border-border shadow-md rounded transition-shadow ${
        isActive ? 'ring-2 ring-amber-500/80 shadow-lg' : ''
      } ${className}`}
      style={{
        width: `${effectiveViewport.width}px`,
        height: `${effectiveViewport.height}px`,
      }}
    >
      <canvas
        ref={canvasRef}
        data-testid={`pdf-canvas-page-${pageNumber}`}
        width={effectiveViewport.width}
        height={effectiveViewport.height}
        className="pdf-page-canvas block w-full h-full rounded"
      />

      {/* Normalized Bounding Box Overlay Layer */}
      <BboxHighlightOverlay
        pageNumber={pageNumber}
        viewport={effectiveViewport}
        rotation={rotation}
        bboxes={bboxes}
        isActive={isActive}
        quote={quote}
      />

      {/* Footer Page Number Tag */}
      <div className="absolute bottom-2 right-2 px-2 py-0.5 bg-black/60 text-white font-mono text-[11px] rounded select-none pointer-events-none">
        Page {pageNumber}
      </div>
    </div>
  );
}
