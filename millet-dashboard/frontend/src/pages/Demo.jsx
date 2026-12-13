import { useMemo, useState } from "react";
import { ArrowRight, Search, Sprout, MapPin, Package, ChevronDown, ChevronUp, FlaskConical } from "lucide-react";
import { Layout } from "../components/Layout.jsx";
import { Badge, Card } from "../components/ui.jsx";

// Illustrative records for UI demonstration only. They are not stored on Fabric.
const DEMO_BATCHES = [
  { id:"DEMO-001", crop:"Finger millet", origin:"Koraput, Odisha", farmer:"Kisan Cooperative A", qty:1000, moisture:12, stage:"Raw grain", status:"Active", date:"2026-01-10", journey:["Farmer registration","Collection centre","Quality check"] },
  { id:"DEMO-002", crop:"Pearl millet", origin:"Barmer, Rajasthan", farmer:"Desert Harvest FPO", qty:850, moisture:11, stage:"Raw grain", status:"Active", date:"2026-01-12", journey:["Farmer registration","Collection centre","Quality check"] },
  { id:"DEMO-003", crop:"Sorghum", origin:"Solapur, Maharashtra", farmer:"Deccan Millet Group", qty:1200, moisture:10, stage:"Cleaned grain", status:"Processed", date:"2026-01-14", journey:["Farmer registration","Collection centre","Cleaning","Storage"] },
  { id:"DEMO-004", crop:"Finger millet", origin:"Mandya, Karnataka", farmer:"Ragi Farmers Collective", qty:640, moisture:12, stage:"Flour", status:"Processed", date:"2026-01-16", journey:["Farmer registration","Collection centre","Cleaning","Milling","Packaging"] },
  { id:"DEMO-005", crop:"Foxtail millet", origin:"Anantapur, Andhra Pradesh", farmer:"Rayalaseema FPO", qty:520, moisture:10, stage:"Raw grain", status:"Active", date:"2026-01-18", journey:["Farmer registration","Collection centre","Quality check"] },
  { id:"DEMO-006", crop:"Pearl millet", origin:"Jodhpur, Rajasthan", farmer:"Marwar Agro Society", qty:1450, moisture:11, stage:"Cleaned grain", status:"Processed", date:"2026-01-20", journey:["Farmer registration","Collection centre","Cleaning","Storage"] },
  { id:"DEMO-007", crop:"Little millet", origin:"Koraput, Odisha", farmer:"Eastern Hills FPO", qty:430, moisture:12, stage:"Raw grain", status:"Active", date:"2026-01-22", journey:["Farmer registration","Collection centre","Quality check"] },
  { id:"DEMO-008", crop:"Sorghum", origin:"Dharwad, Karnataka", farmer:"Malaprabha Farmers Group", qty:900, moisture:10, stage:"Flour", status:"Processed", date:"2026-01-24", journey:["Farmer registration","Collection centre","Cleaning","Milling","Packaging"] },
  { id:"DEMO-009", crop:"Barnyard millet", origin:"Tehri, Uttarakhand", farmer:"Himalayan Grain FPO", qty:380, moisture:11, stage:"Raw grain", status:"Active", date:"2026-01-26", journey:["Farmer registration","Collection centre","Quality check"] },
  { id:"DEMO-010", crop:"Pearl millet", origin:"Bikaner, Rajasthan", farmer:"Thar Organic Collective", qty:1100, moisture:10, stage:"Cleaned grain", status:"Processed", date:"2026-01-28", journey:["Farmer registration","Collection centre","Cleaning","Storage"] },
  { id:"DEMO-011", crop:"Finger millet", origin:"Wayanad, Kerala", farmer:"Western Ghats FPO", qty:720, moisture:12, stage:"Raw grain", status:"Active", date:"2026-02-01", journey:["Farmer registration","Collection centre","Quality check"] },
  { id:"DEMO-012", crop:"Kodo millet", origin:"Dindori, Madhya Pradesh", farmer:"Satpura Millet Society", qty:560, moisture:11, stage:"Flour", status:"Processed", date:"2026-02-03", journey:["Farmer registration","Collection centre","Cleaning","Milling","Packaging"] },
];

export default function Demo() {
  const [query, setQuery] = useState("");
  const [crop, setCrop] = useState("All crops");
  const [selected, setSelected] = useState(DEMO_BATCHES[0]);
  const [showJourney, setShowJourney] = useState(true);
  const crops = ["All crops", ...new Set(DEMO_BATCHES.map((b) => b.crop))];
  const filtered = useMemo(() => DEMO_BATCHES.filter((b) => (crop === "All crops" || b.crop === crop) && `${b.id} ${b.crop} ${b.origin} ${b.farmer}`.toLowerCase().includes(query.toLowerCase())), [query, crop]);
  const total = DEMO_BATCHES.reduce((sum, b) => sum + b.qty, 0);

  return <Layout title="Interactive demo" subtitle="Explore illustrative millet batches and their sample journeys.">
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
      <div className="flex items-center gap-2"><FlaskConical className="h-4 w-4"/><span><b>Demo data</b> · These 12 examples are illustrative and are not recorded on the Fabric ledger.</span></div>
      <Badge tone="mustard">Sample environment</Badge>
    </div>
    <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {[['Sample batches',DEMO_BATCHES.length],['Raw grain',DEMO_BATCHES.filter(b=>b.status==='Active').length],['Processed',DEMO_BATCHES.filter(b=>b.status==='Processed').length],['Sample quantity',`${total.toLocaleString('en-IN')} kg`]].map(([label,value])=><div key={label} className="rounded-xl border border-line bg-surface p-4 shadow-sm"><p className="text-xs font-medium uppercase tracking-wide text-muted">{label}</p><p className="mt-2 text-2xl font-semibold text-ink">{value}</p></div>)}
    </section>
    <div className="grid items-start gap-4 xl:grid-cols-[0.95fr_1.05fr]">
      <Card title="Explore sample batches" subtitle="Search by batch, crop, farmer or origin.">
        <div className="flex flex-wrap gap-2 pb-3">
          <label className="flex min-w-0 flex-1 items-center gap-2 rounded-lg border border-line px-3"><Search className="h-4 w-4 text-muted"/><input aria-label="Search demo batches" className="w-full py-2 text-sm outline-none" placeholder="Search batches…" value={query} onChange={e=>setQuery(e.target.value)}/></label>
          <select aria-label="Filter by crop" className="rounded-lg border border-line bg-white px-2 text-sm" value={crop} onChange={e=>setCrop(e.target.value)}>{crops.map(c=><option key={c}>{c}</option>)}</select>
        </div>
        <div className="space-y-1">
          {filtered.map(b=><button key={b.id} onClick={()=>{setSelected(b);setShowJourney(true)}} className={`flex w-full items-center justify-between gap-3 rounded-lg border px-3 py-3 text-left transition ${selected.id===b.id?'border-sage bg-sage-soft/60':'border-transparent hover:bg-canvas'}`}>
            <span className="min-w-0"><span className="block text-sm font-semibold">{b.id}</span><span className="mt-1 flex items-center gap-1 text-xs text-muted"><MapPin className="h-3 w-3"/>{b.origin} · {b.crop}</span></span>
            <span className="shrink-0 text-right"><span className="block text-sm font-medium">{b.qty.toLocaleString('en-IN')} kg</span><span className="text-xs text-muted">{b.stage}</span></span><ArrowRight className="h-4 w-4 shrink-0 text-muted"/>
          </button>)}
          {filtered.length===0 && <p className="py-8 text-center text-sm text-muted">No sample batches match your search.</p>}
        </div>
        <p className="mt-3 text-xs text-muted">Showing {filtered.length} of {DEMO_BATCHES.length} sample batches.</p>
      </Card>
      <Card title="Batch journey" subtitle="Select a batch to view its sample record and stages.">
        {selected && <>
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4"><div><p className="text-lg font-semibold">{selected.id}</p><p className="mt-1 text-sm text-muted">{selected.crop} · {selected.origin}</p></div><Badge tone={selected.status==='Processed'?'mustard':'sage'}>{selected.stage}</Badge></div>
          <div className="grid grid-cols-2 gap-4 py-4 sm:grid-cols-3"><div><p className="text-xs text-muted">Quantity</p><p className="mt-1 font-semibold">{selected.qty.toLocaleString('en-IN')} kg</p></div><div><p className="text-xs text-muted">Moisture</p><p className="mt-1 font-semibold">{selected.moisture}%</p></div><div className="col-span-2 sm:col-span-1"><p className="text-xs text-muted">Record date</p><p className="mt-1 font-semibold">{selected.date}</p></div><div className="col-span-2 sm:col-span-3"><p className="text-xs text-muted">Farmer / group</p><p className="mt-1 font-semibold">{selected.farmer}</p></div></div>
          <button onClick={()=>setShowJourney(v=>!v)} className="flex w-full items-center justify-between border-t border-line py-3 text-sm font-semibold"><span className="flex items-center gap-2"><Sprout className="h-4 w-4 text-sage-dark"/>Sample traceability journey</span>{showJourney?<ChevronUp className="h-4 w-4"/>:<ChevronDown className="h-4 w-4"/>}</button>
          {showJourney && <ol className="space-y-0 pl-2">{selected.journey.map((step,i)=><li key={step} className="relative flex gap-3 pb-4 last:pb-0"><span className="relative flex w-5 shrink-0 justify-center"><span className="z-10 mt-1 h-3 w-3 rounded-full border-2 border-sage-dark bg-white"/>{i!==selected.journey.length-1&&<span className="absolute top-4 h-full w-px bg-sage/40"/>}</span><span><span className="block text-sm font-medium">{step}</span><span className="text-xs text-muted">Illustrative demo stage</span></span></li>)}</ol>}
          <div className="mt-4 rounded-lg bg-canvas p-3 text-xs leading-relaxed text-muted">This journey is a clickable UI demonstration only. It does not represent verified transactions, real farmer identities or actual ledger events.</div>
        </>}
      </Card>
    </div>
  </Layout>;
}
