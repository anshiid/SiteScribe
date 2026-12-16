import { useEffect, useRef } from "react";

const PAPER = "#ECE9E0";

/**
 * Survey-style terrain lines behind the landing page. The lines roll slowly and rise into a hill
 * under the pointer. When the pointer is idle (or on a phone) a virtual pointer drifts across the
 * terrain, so the page is never dead. With reduced motion it draws one still frame.
 */
export function TerrainBackground() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const pointer = { x: 0, y: 0, tx: 0, ty: 0, last: -1e9 };
    let w = 0;
    let h = 0;
    let raf = 0;
    let running = true;

    function resize() {
      if (!canvas || !ctx) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      pointer.x = pointer.tx = w * 0.68;
      pointer.y = pointer.ty = h * 0.7;
      draw(0);
    }

    function draw(now: number) {
      if (!ctx) return;
      const idle = now - pointer.last > 3500;
      if (idle) {
        pointer.tx = w * (0.58 + 0.28 * Math.cos(now * 0.00035));
        pointer.ty = h * (0.68 + 0.14 * Math.sin(now * 0.00052));
      }
      pointer.x += (pointer.tx - pointer.x) * 0.08;
      pointer.y += (pointer.ty - pointer.y) * 0.08;

      ctx.fillStyle = PAPER;
      ctx.fillRect(0, 0, w, h);

      const rows = 40;
      const top = h * 0.46;
      const bottom = h + 50;
      const spacing = (bottom - top) / rows;
      const step = Math.max(6, Math.round(w / 220));

      const gradient = ctx.createRadialGradient(pointer.x, pointer.y, 0, pointer.x, pointer.y, Math.max(240, w * 0.2));
      gradient.addColorStop(0, "rgba(250, 194, 60, 1)");
      gradient.addColorStop(0.35, "rgba(55, 104, 109, 0.75)");
      gradient.addColorStop(1, "rgba(42, 48, 50, 0.24)");
      ctx.strokeStyle = gradient;
      ctx.lineWidth = 1.2;

      for (let i = 0; i < rows; i += 1) {
        const base = top + i * spacing;
        const depth = i / rows;
        const k = 0.55 + depth * 0.9;
        const dy = base - pointer.y;
        const gy = Math.exp(-(dy * dy) / (2 * 130 * 130));
        const line = new Path2D();
        for (let x = -10; x <= w + 10 + step; x += step) {
          const wave =
            Math.sin(x * 0.0058 + now * 0.0006 + i * 0.35) * 9 * k +
            Math.sin(x * 0.013 - now * 0.0009 + i * 0.8) * 4.5 * k +
            Math.sin(x * 0.0021 + i * 0.11 + now * 0.0002) * 15 * k;
          const dx = x - pointer.x;
          const bump = -92 * Math.exp(-(dx * dx) / (2 * 180 * 180)) * gy;
          const y = base + wave + bump;
          if (x === -10) line.moveTo(x, y);
          else line.lineTo(x, y);
        }
        const area = new Path2D(line);
        area.lineTo(w + 10 + step, h + 60);
        area.lineTo(-10, h + 60);
        area.closePath();
        ctx.fillStyle = PAPER;
        ctx.fill(area);
        ctx.stroke(line);
      }
    }

    function frame(now: number) {
      if (!running) return;
      draw(now);
      raf = requestAnimationFrame(frame);
    }

    function onMove(event: PointerEvent) {
      pointer.tx = event.clientX;
      pointer.ty = event.clientY;
      pointer.last = performance.now();
    }

    function onVisibility() {
      if (document.hidden) {
        running = false;
        cancelAnimationFrame(raf);
      } else if (!reduce && !running) {
        running = true;
        raf = requestAnimationFrame(frame);
      }
    }

    resize();
    window.addEventListener("resize", resize);
    if (!reduce) {
      window.addEventListener("pointermove", onMove, { passive: true });
      document.addEventListener("visibilitychange", onVisibility);
      raf = requestAnimationFrame(frame);
    }
    return () => {
      running = false;
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onMove);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);

  return <canvas ref={ref} className="terrain" aria-hidden="true" />;
}
