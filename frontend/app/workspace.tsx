"use client";

import { usePathname } from "next/navigation";
import { MotionConfig, motion, useReducedMotion } from "framer-motion";
import { useMutationState } from "@tanstack/react-query";
import { Pause, Play } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import Loading from "./loading";
import { Sidebar } from "@/components/layout/sidebar";
import { BottomNav } from "@/components/layout/bottom-nav";
import { useConfig } from "@/lib/use-config";

const standalone = ["/welcome", "/setup", "/login", "/privacy", "/terms"];
const sections = ["/", "/leads", "/outreach", "/signals", "/content", "/settings", "/spend", "/capabilities", "/noise-gate"];

/** Idle ribbon accelerates while a tracked task is running. */
function SignalWave({ paused, toggle }: { paused: boolean; toggle: () => void }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const phase = useRef(0);
  const reduced = useReducedMotion();
  const { data } = useConfig();
  const tasks = useMutationState({
    filters: { status: "pending", mutationKey: ["activity"] },
    select: mutation => String(mutation.options.mutationKey?.[1]),
  });
  const [search, setSearch] = useState(false);
  useEffect(() => {
    const update = (e: Event) => setSearch((e as CustomEvent<boolean>).detail);
    window.addEventListener("pw-search", update);
    return () => window.removeEventListener("pw-search", update);
  }, []);
  const task = search ? "Discovering leads" : tasks[0];
  const accent = data?.brand.accent_hex;

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    let frame = 0;
    let last = 0;
    let pointer = 0.5;
    let target = 0.5;
    const color = getComputedStyle(document.documentElement).getPropertyValue("--accent-rgb").trim();

    function paint() {
      if (!canvas || !ctx) return;
      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      const t = phase.current;
      pointer += (target - pointer) * 0.09;
      ctx.clearRect(0, 0, width, height);
      ctx.fillStyle = "rgb(" + color + ")";
      const columns = Math.ceil(width / 5);
      for (let row = 0; row < 52; row++) {
        const z = row / 52;
        const angle = t * 0.49 + z * 2.9;
        const radius = 0.65 + z * 0.64;
        ctx.globalAlpha = 0.24 + 0.53 * Math.sin(z * Math.PI);
        ctx.beginPath();
        for (let i = 0; i < columns; i++) {
          const u = i / columns;
          const x = width * u;
          const y = height * (0.42 + z * 0.22 +
            0.135 * Math.sin(7 * u + angle) + 0.1 * Math.cos(12 * u - angle * 0.7) +
            0.09 * Math.cos(u * 5 + angle * 0.32) - 0.1 * Math.sin(z * 4 + u * 7 + t * 0.36) +
            0.13 * (pointer - 0.5) * Math.sin(Math.PI * u));
          ctx.moveTo(x + radius, y);
          ctx.arc(x, y, radius, 0, Math.PI * 2);
        }
        ctx.fill();
      }
    }

    function tick(time: number) {
      if (time - last >= 32) {
        phase.current += Math.min(65, time - last) * (task ? 0.002 : 0.00048);
        last = time;
        paint();
      }
      frame = requestAnimationFrame(tick);
    }

    const resize = new ResizeObserver(() => {
      const ratio = Math.min(devicePixelRatio, 2);
      canvas.width = canvas.clientWidth * ratio;
      canvas.height = canvas.clientHeight * ratio;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      paint();
    });
    resize.observe(canvas);
    const observe = new IntersectionObserver(([entry]) => {
      cancelAnimationFrame(frame);
      if (entry.isIntersecting && !paused && !reduced) frame = requestAnimationFrame(tick);
    });
    observe.observe(canvas);
    const move = (event: PointerEvent) => { target = event.clientX / window.innerWidth; };
    window.addEventListener("pointermove", move);
    return () => {
      resize.disconnect();
      observe.disconnect();
      window.removeEventListener("pointermove", move);
      cancelAnimationFrame(frame);
    };
  }, [paused, reduced, accent, task]);

  return (
    <div className="pw-wave">
      <canvas ref={ref} aria-hidden="true" />
      {task && <span role="status" className="pw-working">{task}…</span>}
      <button type="button" onClick={toggle} aria-label={paused ? "Play animation" : "Pause animation"}>
          {paused ? <Play size={13} /> : <Pause size={13} />}
      </button>
    </div>
  );
}

export function Workspace({ children }: { children: ReactNode }) {
  const path = usePathname();
  const [paused, setPaused] = useState(false);
  // The shell and the page share fast queries. Mount the data view after
  // hydration so a badge response cannot change a pending page boundary.
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  const section = sections.includes(path);
  return (
    <MotionConfig reducedMotion="user">
      {standalone.includes(path) ? children : (
        <>
          <Sidebar />
          <BottomNav />
          <main className="pw-main" data-section={section} data-route={path}>
            {(section || path.startsWith("/leads/")) && <SignalWave paused={paused} toggle={() => setPaused(v => !v)} />}
            <motion.div key={path} className="pw-page"
              initial={{ opacity: 0.5, y: 8 }} animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}>
              {ready ? children : <Loading/>}
            </motion.div>
          </main>
        </>
      )}
    </MotionConfig>
  );
}
