import { useRef, type KeyboardEvent, type PointerEvent } from "react";

export function ResizableDivider({
  orientation,
  value,
  min,
  max,
  onChange,
  label,
  step = 8,
}: {
  orientation: "vertical" | "horizontal";
  value: number;
  min: number;
  max: number;
  onChange: (value: number) => void;
  label: string;
  step?: number;
}) {
  const drag = useRef<{ start: number; value: number } | null>(null);
  const clamp = (next: number) => Math.min(max, Math.max(min, Math.round(next)));

  const coordinate = (event: PointerEvent<HTMLDivElement>) =>
    orientation === "vertical" ? event.clientX : event.clientY;

  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { start: coordinate(event), value };
  };

  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (!drag.current) {
      return;
    }
    onChange(clamp(drag.current.value + coordinate(event) - drag.current.start));
  };

  const stopDragging = (event: PointerEvent<HTMLDivElement>) => {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    drag.current = null;
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const decrease = orientation === "vertical" ? "ArrowLeft" : "ArrowUp";
    const increase = orientation === "vertical" ? "ArrowRight" : "ArrowDown";
    if (event.key === decrease) {
      event.preventDefault();
      onChange(clamp(value - step));
    } else if (event.key === increase) {
      event.preventDefault();
      onChange(clamp(value + step));
    } else if (event.key === "Home") {
      event.preventDefault();
      onChange(min);
    } else if (event.key === "End") {
      event.preventDefault();
      onChange(max);
    }
  };

  return (
    <div
      role="separator"
      aria-orientation={orientation}
      aria-label={label}
      aria-valuenow={Math.round(value)}
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuetext={`${Math.round(value)} pixels`}
      tabIndex={0}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={stopDragging}
      onPointerCancel={stopDragging}
      onKeyDown={onKeyDown}
      className={
        orientation === "vertical"
          ? "h-full min-h-8 w-1.5 shrink-0 cursor-col-resize touch-none select-none bg-ops-border/40 hover:bg-ops-accent/60 focus-visible:bg-ops-accent"
          : "my-2 h-1.5 w-full cursor-row-resize touch-none select-none rounded-full bg-ops-border/40 hover:bg-ops-accent/60 focus-visible:bg-ops-accent"
      }
    />
  );
}
