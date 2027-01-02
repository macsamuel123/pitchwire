"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Search, Moon, Sun, Monitor, X, Cable, ArrowRight, Check, Command, Blocks, ShieldCheck } from "lucide-react";

const destinations = [
  ["Overview", "/"], ["Lead pipeline", "/leads"], ["Signal feed", "/signals"],
  ["Outreach inbox", "/outreach"], ["Content studio", "/content"], ["Capabilities", "/capabilities"],
  ["Noise gate", "/noise-gate"], ["Spend & analytics", "/spend"], ["Settings", "/settings"],
  ["Company setup", "/setup"],
];

function Panel({ title, dismiss, children }: { title: string; dismiss: () => void; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    dialog.querySelector<HTMLInputElement>("input[type=search]")?.focus();
    return () => dialog.close();
  }, []);
  return <dialog ref={ref} className="pw-panel" aria-label={title} onCancel={dismiss}
    onClick={e => { if (e.target === e.currentTarget) dismiss(); }}>
    <div className="p-4">
      <div className="flex items-center justify-between pb-3">
        <h2 className="font-semibold tracking-tight">{title}</h2>
        <button className="rounded-full bg-apple-bg p-2" aria-label="Close" onClick={dismiss}><X size={16}/></button>
      </div>
      {children}
    </div>
  </dialog>;
}

// Deliberately isolated. Nothing in this example touches a client or customer record.
const examples = [
  { name: "Read pipeline totals", output: "8 drafts · 3 approved · 2 sent" },
  { name: "Read signals", output: "Northwind opened a data engineering role." },
];

function Playground() {
  const [connected, connect] = useState(false);
  const [allowed, permit] = useState<boolean[]>(examples.map(() => false));
  const [events, log] = useState<string[]>([]);
  function record(value: string) {
    log(old => [new Date().toLocaleTimeString() + " · " + value, ...old].slice(0, 8));
  }
  return <div className="space-y-5 text-sm">
    <div className="rounded-2xl bg-apple-bg p-4">
      <div className="flex items-center gap-2 font-semibold"><Blocks size={18}/> Example assistant</div>
      <p className="my-2 text-apple-subtext">Simulate an MCP client with sample records. No external connection. Closing this window resets the session.</p>
      <button className="rounded-full bg-apple-blue px-4 py-2 text-white" onClick={() => {
        connect(!connected);
        permit(examples.map(() => false));
        record(connected ? "Disconnected and revoked access" : "Demo connected");
      }}>{connected ? "Disconnect demo" : "Connect demo"}</button>
    </div>
    <div>
      <h3 className="flex items-center gap-2 font-semibold"><ShieldCheck size={16}/> Read permissions</h3>
      {examples.map(({name,output},i) => <div key={name} className="flex items-center justify-between border-b py-3">
        <label className="flex items-center gap-2"><input type="checkbox" disabled={!connected} checked={allowed[i]}
          onChange={() => {
            permit(allowed.map((v,j) => i === j ? !v : v));
            record((allowed[i] ? "Revoked · " : "Allowed · ") + name);
          }}/>{name}</label>
        <button disabled={!connected || !allowed[i]} className="text-apple-blue disabled:opacity-40 p-2" aria-label={"Test " + name} onClick={() => record(name + " · " + output)}>Test</button>
      </div>)}
    </div>
    <h3 className="font-semibold">Session activity</h3>
    <ol aria-live="polite" className="text-xs text-apple-subtext space-y-2">
      {!events.length && <li>Connect to try a read permission.</li>}
      {events.map((event,i) => <li key={i}>{event}</li>)}
    </ol>
  </div>;
}

export function Sandbox() {
  const [open, set] = useState(false);
  return <>
    <button onClick={() => set(true)} className="flex items-center gap-2 rounded-full bg-apple-bg px-4 py-2 text-sm"><Cable size={17}/> MCP sandbox <ArrowRight size={14}/></button>
    {open && <Panel dismiss={() => set(false)} title="MCP sandbox"><Playground/></Panel>}
  </>;
}

export function Studio() {
  const router = useRouter();
  const [panel, set] = useState<"commands" | "sandbox" | null>(null);
  const [query, search] = useState("");
  const [index, select] = useState(0);
  const [dark, theme] = useState(false);
  const preference = useRef<string | null>(null);
  const active = useRef<HTMLButtonElement>(null);
  function launch() {
    search(""); select(0); set("commands");
  }
  function apply(mode: string | null) {
    preference.current = mode;
    const night = mode === "dark" || (mode !== "light" && window.matchMedia("(prefers-color-scheme: dark)").matches);
    document.documentElement.dataset.theme = night ? "dark" : "light";
    theme(night);
  }
  useEffect(() => {
    const system = window.matchMedia("(prefers-color-scheme: dark)");
    function sync() {
      let mode = null;
      try { mode = localStorage.getItem("pw-mode"); } catch { /* Storage may be disabled. */ }
      apply(mode);
    }
    function change() {
      if (!preference.current) apply(null);
    }
    sync();
    system.addEventListener("change", change);
    window.addEventListener("storage", sync);
    return () => {
      system.removeEventListener("change", change);
      window.removeEventListener("storage", sync);
    };
  }, []);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== "k" || document.querySelector('dialog[open], [role="dialog"]')) return;
      e.preventDefault();
      launch();
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  function choose(mode: "dark" | "light" | null) {
    apply(mode);
    try {
      if (mode) localStorage.setItem("pw-mode", mode);
      else localStorage.removeItem("pw-mode");
    } catch { /* Keep the in-memory preference. */ }
  }
  function toggle() { choose(dark ? "light" : "dark"); }
  const ThemeIcon = dark ? Sun : Moon;
  const appearance = dark ? "Light mode" : "Dark mode";
  const commands = [
    { label: "MCP sandbox", icon: Cable, run: () => set("sandbox") },
    { label: appearance, icon: ThemeIcon, run: () => { toggle(); set(null); } },
    { label: "Use device theme", icon: Monitor, run: () => { choose(null); set(null); } },
    ...destinations.map(([label, path]) => ({ label, icon: ArrowRight, run: () => { set(null); router.push(path); } })),
  ].filter(c => c.label.toLowerCase().includes(query.trim().toLowerCase()));
  useEffect(() => { active.current?.scrollIntoView({ block: "nearest" }); }, [index, query, panel]);
  return <>
    <button className="p-2" onClick={launch} title="Commands (⌘ K / Ctrl K)" aria-label="Open commands"><Command size={18}/></button>
    <button className="pw-theme" onClick={toggle} title={appearance} aria-label={appearance}><ThemeIcon size={18}/></button>
    {panel === "sandbox" && <Panel key="mcp" title="MCP sandbox" dismiss={() => set(null)}><Playground/></Panel>}
    {panel === "commands" && <Panel key="commands" title="Workspace commands" dismiss={() => set(null)}>
      <label className="flex items-center gap-3 p-3 bg-apple-bg rounded-xl"><Search size={16}/>
        <input type="search" className="bg-transparent flex-1 min-w-0 outline-none" placeholder="Find a page or action" aria-label="Search commands"
          value={query} onChange={e => { search(e.target.value); select(0); }} onKeyDown={e => {
            const n = commands.length;
            if (!n) return;
            if (e.key === "Enter") commands[index].run();
            if (["ArrowUp","ArrowDown"].includes(e.key)) {
              e.preventDefault();
              select((index + (e.key === "ArrowDown" ? 1 : -1) + n) % n);
            }
          }}/>
      </label>
      <div className="mt-3 space-y-1 overflow-y-auto max-h-[44dvh]">
        {commands.map(({ label, icon: Icon, run }, i) => <button key={label} ref={i === index ? active : null}
          onClick={run} className={"flex items-center gap-3 w-full rounded-xl p-3 text-sm hover:bg-apple-bg " + (i === index ? "bg-apple-bg font-semibold" : "")}>
          <Icon size={16}/>{label}{i === index && <Check className="ml-auto" size={14}/>}
        </button>)}
        {!commands.length && <p className="p-4 text-sm">No matching commands</p>}
      </div>
      <p className="mt-4 text-xs text-apple-subtext">⌘ K / Ctrl K to open · ↑ ↓ to browse · Enter to select</p>
    </Panel>}
  </>;
}
