import { useRef, useState } from 'react';
import { MoveHorizontal } from 'lucide-react';

interface BeforeAfterSliderProps {
  beforeUrl: string;
  afterUrl: string;
  alt: string;
}

export function BeforeAfterSlider({ beforeUrl, afterUrl, alt }: BeforeAfterSliderProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState(50);
  const [dragging, setDragging] = useState(false);

  const updateFromClientX = (clientX: number) => {
    const rect = containerRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0) return;
    const pct = ((clientX - rect.left) / rect.width) * 100;
    setPosition(Math.max(0, Math.min(100, pct)));
  };

  return (
    <div className="space-y-2">
      <div
        ref={containerRef}
        className="relative aspect-[16/11] w-full cursor-ew-resize select-none overflow-hidden rounded-2xl border border-stonewarm-200 bg-stonewarm-200/40"
        onPointerDown={(e) => {
          setDragging(true);
          e.currentTarget.setPointerCapture(e.pointerId);
          updateFromClientX(e.clientX);
        }}
        onPointerMove={(e) => {
          if (dragging) updateFromClientX(e.clientX);
        }}
        onPointerUp={() => setDragging(false)}
        onPointerCancel={() => setDragging(false)}
      >
        {/* After (Restored) base layer */}
        <img
          src={afterUrl}
          alt={`${alt} — restored`}
          draggable={false}
          className="h-full w-full object-cover"
        />

        {/* Before (Original) clipped layer */}
        <div
          className="absolute inset-0 overflow-hidden"
          style={{ clipPath: `inset(0 ${100 - position}% 0 0)` }}
        >
          <img
            src={beforeUrl}
            alt={`${alt} — original scan`}
            draggable={false}
            className="h-full w-full object-cover"
          />
        </div>

        {/* Divider line & handle */}
        <div
          className="pointer-events-none absolute inset-y-0 w-0.5 bg-cream-50/95 shadow"
          style={{ left: `${position}%` }}
        >
          <div className="slider-handle-shadow absolute left-1/2 top-1/2 flex h-9 w-9 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full border border-stonewarm-200 bg-cream-50 text-slateink-800">
            <MoveHorizontal className="h-4 w-4" />
          </div>
        </div>

        {/* Corner Labels */}
        <span className="pointer-events-none absolute left-3 top-3 rounded-full bg-slateink-900/70 px-2.5 py-1 text-[11px] font-medium text-cream-50 backdrop-blur-sm">
          Original Scan
        </span>
        <span className="pointer-events-none absolute right-3 top-3 rounded-full bg-terracotta-600/85 px-2.5 py-1 text-[11px] font-medium text-cream-50 backdrop-blur-sm">
          OpenCV Restored
        </span>
      </div>

      {/* Keyboard-accessible range control */}
      <div className="flex items-center justify-between gap-3 px-1">
        <span className="text-[11px] font-medium text-stonewarm-500">Before</span>
        <input
          type="range"
          min={0}
          max={100}
          value={Math.round(position)}
          onChange={(e) => setPosition(Number(e.target.value))}
          aria-label="Compare original and restored photograph"
          className="h-1.5 flex-1 cursor-pointer appearance-none rounded-full bg-stonewarm-200 accent-terracotta-600"
        />
        <span className="text-[11px] font-medium text-stonewarm-500">After</span>
      </div>
    </div>
  );
}
