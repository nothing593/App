import { useEffect, useRef } from "react";

/** Slow-drifting violet/gold aurora with rising gold dust, drawn on a canvas. Static when reduced motion is set. */
export function Aurora() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    let w = 0;
    let h = 0;
    const resize = () => {
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener("resize", resize);

    const blobs = [
      { x: 0.15, y: 0.1, r: 0.55, c: "123, 92, 196", a: 0.32, s: 0.00007, p: 0 },
      { x: 0.85, y: 0.2, r: 0.5, c: "217, 180, 90", a: 0.16, s: 0.00009, p: 2 },
      { x: 0.6, y: 0.9, r: 0.6, c: "70, 40, 140", a: 0.35, s: 0.00006, p: 4 },
      { x: 0.2, y: 0.8, r: 0.4, c: "180, 120, 60", a: 0.1, s: 0.0001, p: 1 },
    ];
    const count = w < 600 ? 40 : 90;
    const dust = Array.from({ length: count }, () => ({
      x: Math.random(),
      y: Math.random(),
      r: Math.random() * 1.6 + 0.4,
      v: Math.random() * 0.00006 + 0.00002,
      tw: Math.random() * Math.PI * 2,
    }));

    let raf = 0;
    const draw = (t: number) => {
      ctx.clearRect(0, 0, w, h);
      ctx.globalCompositeOperation = "lighter";
      for (const b of blobs) {
        const bx = (b.x + Math.sin(t * b.s + b.p) * 0.08) * w;
        const by = (b.y + Math.cos(t * b.s * 1.3 + b.p) * 0.06) * h;
        const rad = b.r * Math.max(w, h);
        const g = ctx.createRadialGradient(bx, by, 0, bx, by, rad);
        g.addColorStop(0, `rgba(${b.c}, ${b.a})`);
        g.addColorStop(1, `rgba(${b.c}, 0)`);
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, w, h);
      }
      for (const d of dust) {
        if (!reduce) {
          d.y -= d.v * 16;
          if (d.y < -0.02) {
            d.y = 1.02;
            d.x = Math.random();
          }
        }
        const alpha = 0.25 + 0.35 * Math.sin(t * 0.002 + d.tw) ** 2;
        ctx.beginPath();
        ctx.arc(d.x * w + Math.sin(t * 0.0005 + d.tw) * 8, d.y * h, d.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(245, 220, 147, ${alpha})`;
        ctx.fill();
      }
      ctx.globalCompositeOperation = "source-over";
      if (!reduce) raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    const onVis = () => {
      cancelAnimationFrame(raf);
      if (!document.hidden && !reduce) raf = requestAnimationFrame(draw);
    };
    document.addEventListener("visibilitychange", onVis);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, []);

  return (
    <>
      <canvas ref={ref} className="aurora" aria-hidden="true" />
      <div className="vignette" aria-hidden="true" />
    </>
  );
}
