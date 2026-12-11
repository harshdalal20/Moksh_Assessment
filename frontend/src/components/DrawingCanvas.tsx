import React, { useCallback, useEffect, useRef, useState } from 'react';
import { DrawingObject } from '../types/drawing';

export interface FocusRequest {
  objectId: string;
  nonce: number;
}

export interface DrawingCanvasProps {
  imageUrl: string;
  imageWidth: number;
  imageHeight: number;
  objects: DrawingObject[];
  showBoxes?: boolean;
  showMasks?: boolean;
  showLabels?: boolean;
  selectedObjectId?: string | null;
  onSelectObject?: (obj: DrawingObject) => void;
  focusRequest?: FocusRequest | null;
  overlayImageUrl?: string | null;
  showOverlayImage?: boolean;
  className?: string;
}

interface TransformState {
  scale: number;
  translateX: number;
  translateY: number;
}

const MIN_SCALE = 0.2;
const MAX_SCALE = 8.0;

function clampScale(value: number): number {
  return Math.max(MIN_SCALE, Math.min(MAX_SCALE, value));
}

function extractMaskPolygons(
  maskData: Record<string, unknown> | unknown[] | null,
  imageWidth: number,
  imageHeight: number
): string[] {
  if (!maskData) {
    return [];
  }

  let rawPolygons: unknown[] = [];
  if (Array.isArray(maskData)) {
    if (
      maskData.length > 0 &&
      Array.isArray(maskData[0]) &&
      typeof (maskData[0] as unknown[])[0] === 'number'
    ) {
      rawPolygons = [maskData];
    } else {
      rawPolygons = maskData;
    }
  } else if (typeof maskData === 'object') {
    const candidate =
      (maskData as Record<string, unknown>).polygons ??
      (maskData as Record<string, unknown>).points ??
      (maskData as Record<string, unknown>).segmentation;
    if (Array.isArray(candidate)) {
      if (
        candidate.length > 0 &&
        Array.isArray(candidate[0]) &&
        typeof (candidate[0] as unknown[])[0] === 'number'
      ) {
        rawPolygons = [candidate];
      } else {
        rawPolygons = candidate;
      }
    }
  }

  const polygonStrings: string[] = [];
  for (const poly of rawPolygons) {
    if (!Array.isArray(poly) || poly.length < 3) {
      continue;
    }
    const pts: string[] = [];
    for (const pt of poly) {
      if (!Array.isArray(pt) || pt.length < 2) {
        continue;
      }
      const rawX = Number(pt[0]);
      const rawY = Number(pt[1]);
      if (Number.isNaN(rawX) || Number.isNaN(rawY)) {
        continue;
      }
      // Convert normalized [0, 1] coordinates to pixel coordinates when needed
      const px = rawX <= 1.0 && rawY <= 1.0 ? rawX * imageWidth : rawX;
      const py = rawX <= 1.0 && rawY <= 1.0 ? rawY * imageHeight : rawY;
      pts.push(`${px.toFixed(1)},${py.toFixed(1)}`);
    }
    if (pts.length >= 3) {
      polygonStrings.push(pts.join(' '));
    }
  }
  return polygonStrings;
}

export const DrawingCanvas: React.FC<DrawingCanvasProps> = ({
  imageUrl,
  imageWidth,
  imageHeight,
  objects,
  showBoxes = true,
  showMasks = true,
  showLabels = true,
  selectedObjectId = null,
  onSelectObject,
  focusRequest = null,
  overlayImageUrl = null,
  showOverlayImage = false,
  className = '',
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [transform, setTransform] = useState<TransformState>({
    scale: 1,
    translateX: 0,
    translateY: 0,
  });
  const [isDragging, setIsDragging] = useState(false);
  const dragStartRef = useRef<{ x: number; y: number; tx: number; ty: number } | null>(
    null
  );
  const [imageError, setImageError] = useState(false);

  const safeWidth = imageWidth > 0 ? imageWidth : 1000;
  const safeHeight = imageHeight > 0 ? imageHeight : 1000;

  const fitToContainer = useCallback(() => {
    const container = containerRef.current;
    if (!container) {
      setTransform({ scale: 1, translateX: 0, translateY: 0 });
      return;
    }
    const rect = container.getBoundingClientRect();
    const availW = rect.width > 0 ? rect.width - 32 : 800;
    const availH = rect.height > 0 ? rect.height - 32 : 600;
    const fitScale = clampScale(
      Math.min(availW / safeWidth, availH / safeHeight, 1.5)
    );
    const tx = (rect.width - safeWidth * fitScale) / 2;
    const ty = (rect.height - safeHeight * fitScale) / 2;
    setTransform({
      scale: fitScale,
      translateX: Number.isFinite(tx) ? tx : 0,
      translateY: Number.isFinite(ty) ? ty : 0,
    });
  }, [safeHeight, safeWidth]);

  const resetZoom = useCallback(() => {
    const container = containerRef.current;
    if (!container) {
      setTransform({ scale: 1, translateX: 0, translateY: 0 });
      return;
    }
    const rect = container.getBoundingClientRect();
    setTransform({
      scale: 1,
      translateX: (rect.width - safeWidth) / 2,
      translateY: (rect.height - safeHeight) / 2,
    });
  }, [safeHeight, safeWidth]);

  useEffect(() => {
    setImageError(false);
    fitToContainer();
  }, [imageUrl, fitToContainer]);

  // Programmatic pan/zoom to a selected object's bounding box
  useEffect(() => {
    if (!focusRequest) {
      return;
    }
    const target = objects.find((o) => o.id === focusRequest.objectId);
    const container = containerRef.current;
    if (!target || !container) {
      return;
    }
    const rect = container.getBoundingClientRect();
    const vpW = rect.width || 800;
    const vpH = rect.height || 600;

    const box = target.pixel_bbox;
    const boxW = Math.max(box.width, 20);
    const boxH = Math.max(box.height, 20);

    const targetScale = clampScale(
      Math.min((vpW * 0.4) / boxW, (vpH * 0.4) / boxH, 3.5)
    );
    const centerX = box.x + box.width / 2;
    const centerY = box.y + box.height / 2;

    setTransform({
      scale: targetScale,
      translateX: vpW / 2 - centerX * targetScale,
      translateY: vpH / 2 - centerY * targetScale,
    });
  }, [focusRequest, objects]);

  const zoomBy = (factor: number) => {
    const container = containerRef.current;
    const rect = container?.getBoundingClientRect();
    const cx = rect ? rect.width / 2 : 400;
    const cy = rect ? rect.height / 2 : 300;

    setTransform((prev) => {
      const nextScale = clampScale(prev.scale * factor);
      const ratio = nextScale / prev.scale;
      return {
        scale: nextScale,
        translateX: cx - (cx - prev.translateX) * ratio,
        translateY: cy - (cy - prev.translateY) * ratio,
      };
    });
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    e.preventDefault();
    const container = containerRef.current;
    if (!container) {
      return;
    }
    const rect = container.getBoundingClientRect();
    const pointerX = e.clientX - rect.left;
    const pointerY = e.clientY - rect.top;
    const factor = e.deltaY < 0 ? 1.15 : 0.87;

    setTransform((prev) => {
      const nextScale = clampScale(prev.scale * factor);
      const ratio = nextScale / prev.scale;
      return {
        scale: nextScale,
        translateX: pointerX - (pointerX - prev.translateX) * ratio,
        translateY: pointerY - (pointerY - prev.translateY) * ratio,
      };
    });
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) {
      return;
    }
    setIsDragging(true);
    dragStartRef.current = {
      x: e.clientX,
      y: e.clientY,
      tx: transform.translateX,
      ty: transform.translateY,
    };
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!isDragging || !dragStartRef.current) {
      return;
    }
    const dx = e.clientX - dragStartRef.current.x;
    const dy = e.clientY - dragStartRef.current.y;
    setTransform((prev) => ({
      ...prev,
      translateX: dragStartRef.current!.tx + dx,
      translateY: dragStartRef.current!.ty + dy,
    }));
  };

  const handlePointerUp = () => {
    setIsDragging(false);
    dragStartRef.current = null;
  };

  return (
    <div
      className={`flex flex-col overflow-hidden rounded-lg border border-slate-200 bg-slate-900 ${className}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-700 bg-slate-800 px-3 py-2 text-xs text-slate-200">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => zoomBy(1.25)}
            aria-label="Zoom in"
            className="rounded border border-slate-600 bg-slate-700 px-2 py-1 font-medium hover:bg-slate-600"
          >
            +
          </button>
          <button
            type="button"
            onClick={() => zoomBy(0.8)}
            aria-label="Zoom out"
            className="rounded border border-slate-600 bg-slate-700 px-2 py-1 font-medium hover:bg-slate-600"
          >
            −
          </button>
          <button
            type="button"
            onClick={fitToContainer}
            className="rounded border border-slate-600 bg-slate-700 px-2.5 py-1 font-medium hover:bg-slate-600"
          >
            Fit
          </button>
          <button
            type="button"
            onClick={resetZoom}
            className="rounded border border-slate-600 bg-slate-700 px-2.5 py-1 font-medium hover:bg-slate-600"
          >
            100%
          </button>
          <span className="ml-2 font-mono text-slate-300">
            {Math.round(transform.scale * 100)}%
          </span>
        </div>

        <div className="text-slate-400">
          {safeWidth} × {safeHeight} px • Drag to pan, scroll to zoom
        </div>
      </div>

      <div
        ref={containerRef}
        data-testid="drawing-canvas-viewport"
        onWheel={handleWheel}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={handlePointerUp}
        className={`relative h-[540px] w-full select-none overflow-hidden ${
          isDragging ? 'cursor-grabbing' : 'cursor-grab'
        }`}
      >
        {imageError ? (
          <div className="flex h-full items-center justify-center text-sm text-red-300">
            Failed to load drawing image.
          </div>
        ) : (
          <div
            data-testid="drawing-canvas-stage"
            style={{
              width: `${safeWidth}px`,
              height: `${safeHeight}px`,
              transform: `translate(${transform.translateX}px, ${transform.translateY}px) scale(${transform.scale})`,
              transformOrigin: '0 0',
            }}
            className="relative will-change-transform"
          >
            <img
              src={imageUrl}
              alt="Floor plan drawing"
              width={safeWidth}
              height={safeHeight}
              draggable={false}
              onError={() => setImageError(true)}
              className="block h-full w-full bg-white object-contain"
            />

            {showOverlayImage && overlayImageUrl && (
              <img
                src={overlayImageUrl}
                alt="Revision difference overlay"
                width={safeWidth}
                height={safeHeight}
                draggable={false}
                className="pointer-events-none absolute inset-0 h-full w-full opacity-75"
              />
            )}

            <svg
              data-testid="drawing-canvas-overlay"
              viewBox={`0 0 ${safeWidth} ${safeHeight}`}
              width={safeWidth}
              height={safeHeight}
              className="absolute inset-0 h-full w-full"
            >
              {objects.map((obj) => {
                const isSelected = obj.id === selectedObjectId;
                const { x, y, width, height } = obj.pixel_bbox;
                const polygons = showMasks
                  ? extractMaskPolygons(obj.mask_data, safeWidth, safeHeight)
                  : [];

                return (
                  <g
                    key={obj.id}
                    data-testid={`object-overlay-${obj.id}`}
                    data-class-name={obj.current_label}
                    onClick={(e) => {
                      e.stopPropagation();
                      onSelectObject?.(obj);
                    }}
                    className="cursor-pointer"
                  >
                    {showMasks &&
                      polygons.map((pts, idx) => (
                        <polygon
                          key={idx}
                          points={pts}
                          fill={obj.display_color}
                          fillOpacity={isSelected ? 0.45 : 0.25}
                          stroke={obj.display_color}
                          strokeWidth={isSelected ? 2 : 1}
                        />
                      ))}

                    {showBoxes && (
                      <rect
                        x={x}
                        y={y}
                        width={Math.max(width, 1)}
                        height={Math.max(height, 1)}
                        fill={obj.display_color}
                        fillOpacity={isSelected ? 0.18 : 0.05}
                        stroke={obj.display_color}
                        strokeWidth={isSelected ? 3 : 1.5}
                        strokeDasharray={
                          obj.annotation_source === 'prediction'
                            ? '4 2'
                            : undefined
                        }
                      />
                    )}

                    {showLabels && (showBoxes || showMasks) && (
                      <g>
                        <rect
                          x={x}
                          y={Math.max(0, y - 16)}
                          width={Math.max(48, obj.current_label.length * 7 + 12)}
                          height={16}
                          rx={2}
                          fill={obj.display_color}
                        />
                        <text
                          x={x + 4}
                          y={Math.max(11, y - 4)}
                          fontSize="10"
                          fontWeight="600"
                          fill="#FFFFFF"
                        >
                          {obj.current_label}
                        </text>
                      </g>
                    )}
                  </g>
                );
              })}
            </svg>
          </div>
        )}
      </div>
    </div>
  );
};
