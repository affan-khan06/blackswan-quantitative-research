import { lazy, Suspense, useEffect, useState } from 'react'
const SimulationLab = lazy(() => import('./SimulationLab'))
const ResearchPages = lazy(() => import('./ResearchPages'))

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
const sections = ['Command Center', 'Simulation Lab', 'Distribution Analytics', 'Regime Intelligence', 'Stress Testing Lab', 'Model Validation', 'Research Reports']
type Dataset = { symbol: string; exchange: string; observation_count: number; observed_start: string; observed_end: string; source: string; validation_status: string }
type Experiment = { experiment_id: string; created_at: string; method: string; paths: number; horizon: number; initial_capital: number; assets: string[]; weights: number[]; model_configuration: { rebalancing: 'buy_and_hold'|'daily' }; risk: Record<string, number> }

export default function App() {
  const [section, setSection] = useState(sections[0])
  const [datasets, setDatasets] = useState<Dataset[]>([])
  const [experiments, setExperiments] = useState<Experiment[]>([])
  const [status, setStatus] = useState<'loading'|'ready'|'offline'>('loading')
  const [uploadMessage, setUploadMessage] = useState('')
  const [portfolioRisk, setPortfolioRisk] = useState<any>(null)
  const [currentRegime, setCurrentRegime] = useState('')
  const [uploading, setUploading] = useState(false)
  async function refresh() { try { const [r,e]=await Promise.all([fetch(`${API}/market-data`),fetch(`${API}/experiments`)]); if(!r.ok) throw new Error(); const d=await r.json(); setDatasets(d.datasets); setExperiments(e.ok?await e.json():[]); setStatus('ready') } catch { setStatus('offline') } }
  useEffect(() => { if(section==='Command Center') void refresh() }, [section])
  useEffect(() => {
    if(section!=='Command Center'||!experiments.length) return
    const latest=experiments[0]
    fetch(`${API}/risk/portfolio`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({symbols:latest.assets,weights:latest.weights,initial_capital:latest.initial_capital,confidence:latest.risk.confidence,rebalancing:latest.model_configuration?.rebalancing||'buy_and_hold'})}).then(r=>r.ok?r.json():Promise.reject()).then(setPortfolioRisk).catch(()=>setPortfolioRisk(null))
    const benchmark=latest.assets[0]
    fetch(`${API}/research/regimes/${benchmark}`).then(r=>r.ok?r.json():Promise.reject()).then(d=>setCurrentRegime(d.timeline?.length?d.timeline[d.timeline.length-1].regime:'')).catch(()=>setCurrentRegime(''))
  },[section,experiments])
  async function upload(form: FormData) {
    setUploading(true); setUploadMessage('')
    try { const r=await fetch(`${API}/market-data/upload`,{method:'POST',body:form}); const d=await r.json(); if(!r.ok) throw new Error(d.detail || 'Import failed'); setUploadMessage(`${d.symbol}: ${d.observation_count} validated rows, ${d.observed_start}–${d.observed_end}`); await refresh() }
    catch(e){setUploadMessage(e instanceof Error?e.message:'Import failed')} finally {setUploading(false)}
  }
  return <div className="shell">
    <aside className="sidebar">
      <div className="brand"><span className="mark">B</span><div><b>BLACKSWAN</b><small>QUANT RESEARCH</small></div></div>
      <div className="nav-label">WORKSPACE</div>
      <nav>{sections.map((s, i) => <button key={s} className={section===s?'active':''} onClick={()=>setSection(s)}><span className="nav-index">0{i+1}</span>{s}</button>)}</nav>
      <div className="sidebar-bottom"><span className={`status-dot ${status==='ready'?'online':''}`}></span><span>API {status==='loading'?'CONNECTING':status==='ready'?'CONNECTED':'UNAVAILABLE'}</span><small>RESEARCH ENVIRONMENT</small></div>
    </aside>
    <main>
      <header><div><span className="eyebrow">INDIA MARKETS / END OF DAY</span><h1>{section}</h1></div><div className="header-right"><span className="live-dot"></span><span>RESEARCH MODE</span><div className="avatar">Q</div></div></header>
      <section className="content">
        <div className="notice"><strong>MODEL UNCERTAINTY</strong><span>Simulation outputs are conditional estimates under stated assumptions. They are not guaranteed forecasts.</span></div>
        {section==='Simulation Lab' ? <Suspense fallback={<div className="empty"><span className="spinner"/><h3>Loading simulation workspace</h3><p>Preparing interactive research charts.</p></div>}><SimulationLab datasets={datasets} /></Suspense> : section==='Command Center' ? <>
        <div className="section-heading"><div><span className="eyebrow">DATA FOUNDATION</span><h2>Market observations</h2></div><span className="count">{datasets.length.toString().padStart(2,'0')} DATASETS</span></div>
        <form className="upload-bar" onSubmit={e=>{e.preventDefault();const f=e.currentTarget;const form=new FormData(f);void upload(form);f.reset()}}><input name="symbol" required placeholder="SYMBOL e.g. RELIANCE"/><input name="exchange" defaultValue="NSE" required/><input name="source" required placeholder="Source / license provenance"/><input type="file" name="file" accept=".csv,text/csv" required/><button disabled={uploading}>{uploading?'IMPORTING…':'IMPORT LICENSED CSV'}</button></form>
        {uploadMessage && <div className="upload-message">{uploadMessage}</div>}
        {status==='loading' ? <div className="empty"><span className="spinner"/><h3>Connecting to research API</h3><p>Waiting for the actual dataset catalog.</p></div> : status==='offline' ? <div className="empty"><div className="empty-icon">!</div><h3>API is not available</h3><p>Start the backend to load datasets and run research. No sample results are shown.</p><code>uvicorn app.main:app --reload</code></div> : datasets.length===0 ? <div className="empty"><div className="empty-icon">∅</div><h3>No market data imported</h3><p>Import an OHLCV CSV for a dataset to appear here. BLACKSWAN does not fabricate metrics or substitute missing observations.</p><div className="steps"><span><b>01</b> Prepare a licensed CSV</span><span><b>02</b> Import via <code>/api/v1/market-data/import</code></span><span><b>03</b> Configure and run a simulation</span></div></div> : <div className="dataset-list">{datasets.map(d=><div className="dataset" key={d.symbol}><div><b>{d.symbol}</b><small>{d.exchange} · {d.source}</small></div><span>{d.observation_count.toLocaleString()} sessions</span><span>{d.observed_start} → {d.observed_end}</span><em>{d.validation_status}</em></div>)}</div>}
        <div className="section-heading lower"><div><span className="eyebrow">EXPERIMENT WORKSPACE</span><h2>Research results</h2></div><span className="count">{experiments.length.toString().padStart(2,'0')} EXPERIMENTS</span></div>
        {experiments.length ? <><div className="metric-grid command-metrics"><div className="metric"><small>INITIAL PORTFOLIO CAPITAL</small><b>₹{experiments[0].initial_capital.toLocaleString('en-IN',{maximumFractionDigits:0})}</b></div><div className="metric"><small>TERMINAL LOSS VaR</small><b>₹{experiments[0].risk.var.toLocaleString('en-IN',{maximumFractionDigits:0})}</b></div><div className="metric"><small>EXPECTED SHORTFALL</small><b>₹{experiments[0].risk.expected_shortfall.toLocaleString('en-IN',{maximumFractionDigits:0})}</b></div><div className="metric"><small>ANNUALIZED PORTFOLIO VOLATILITY</small><b>{portfolioRisk?`${(portfolioRisk.annualized_portfolio_volatility*100).toFixed(2)}%`:'COMPUTING'}</b></div><div className="metric"><small>LAST OOS HMM REGIME</small><b>{currentRegime?currentRegime.replace(/_/g,' ').toUpperCase():'NOT AVAILABLE'}</b></div><div className="metric"><small>MODEL STATUS</small><b>COMPLETED · {experiments[0].method.toUpperCase()}</b></div></div><div className="latest-result"><div><span className="eyebrow">LATEST COMPLETED RUN</span><h3>{experiments[0].method.replace(/_/g,' ').toUpperCase()}</h3><p>{experiments[0].experiment_id} · {new Date(experiments[0].created_at).toLocaleString()} · {experiments[0].paths.toLocaleString()} paths · {experiments[0].horizon} sessions</p></div><button onClick={()=>setSection('Distribution Analytics')}>VIEW DISTRIBUTION <span>→</span></button></div>{portfolioRisk&&<div className="contribution-list"><span className="eyebrow">ANNUALIZED COMPONENT VOLATILITY CONTRIBUTIONS</span>{Object.entries(portfolioRisk.annualized_component_volatility).map(([asset,value])=><span key={asset}>{asset}<b>{(Number(value)*100).toFixed(2)}%</b></span>)}</div>}</> : <div className="result-empty"><div className="result-symbol">↗</div><div><h3>Results appear after a completed run</h3><p>VaR, expected shortfall, distributions and path charts are only rendered from backend experiment outputs.</p></div><button onClick={()=>setSection('Simulation Lab')}>OPEN SIMULATION LAB <span>→</span></button></div>}
        <footer><span>BLACKSWAN · v0.1.0</span><span>252 SESSION ANNUALIZATION · RETURNS AND RISK ARE SAMPLE-DEPENDENT</span></footer>
        </> : <Suspense fallback={<div className="empty"><span className="spinner"/><h3>Loading research workspace</h3><p>Preparing backend driven research results.</p></div>}><ResearchPages section={section} datasets={datasets}/></Suspense>}
      </section>
    </main>
  </div>
}
