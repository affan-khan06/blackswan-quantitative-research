import { useEffect, useMemo, useState } from 'react'
import Plot from 'react-plotly.js'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
type Dataset = { symbol: string; observation_count: number; validation_status: string }
type Job = { job_id: string; status: string; error?: string; result?: { sample_paths: number[][]; terminal_values: number[]; risk: Record<string, number>; method: string; horizon: number } }

export default function SimulationLab({ datasets }: { datasets: Dataset[] }) {
  const [selected, setSelected] = useState<string[]>([])
  const [weightsText, setWeightsText] = useState('')
  const [method, setMethod] = useState('historical_bootstrap')
  const [paths, setPaths] = useState(5000)
  const [blockSize, setBlockSize] = useState(5)
  const [rebalancing, setRebalancing] = useState<'buy_and_hold'|'daily'>('buy_and_hold')
  const [horizon, setHorizon] = useState(21)
  const [capital, setCapital] = useState(1000000)
  const [confidence, setConfidence] = useState(.95)
  const [seed, setSeed] = useState(7)
  const [crisisCorrelation, setCrisisCorrelation] = useState('')
  const [job, setJob] = useState<Job | null>(null)
  const [error, setError] = useState('')
  const busy = job?.status === 'queued' || job?.status === 'running'

  useEffect(() => {
    if (!job || !busy) return
    const timer = window.setInterval(() => fetch(`${API}/simulations/${job.job_id}`).then(r=>r.json()).then(setJob).catch(()=>setError('Could not retrieve simulation status')),
      1200)
    return () => window.clearInterval(timer)
  }, [job?.job_id, busy])

  const weights = useMemo(() => weightsText.split(',').map(x => Number(x.trim())).filter(x => Number.isFinite(x)), [weightsText])
  async function start() {
    setError(''); setJob(null)
    try {
      const response = await fetch(`${API}/simulations`, { method: 'POST', headers: {'Content-Type':'application/json'},
        body: JSON.stringify({ symbols: selected, weights, method, paths, horizon, initial_capital: capital, confidence, seed,
          block_size: blockSize, rebalancing, crisis_correlation: method==='regime_switching' && crisisCorrelation!=='' ? Number(crisisCorrelation) : null }) })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail?.[0]?.msg || body.detail || 'Request failed')
      setJob(body)
    } catch (e) { setError(e instanceof Error ? e.message : 'Simulation request failed') }
  }
  return <div className="lab-grid">
    <section className="form-panel">
      <div className="panel-head"><div><span className="eyebrow">CONFIGURATION</span><h2>Simulation parameters</h2></div><span className="count">REPRODUCIBLE RUN</span></div>
      <label>ASSETS <span>Select imported observations</span></label>
      <div className="asset-select">{datasets.length ? datasets.map(d=><button key={d.symbol} className={selected.includes(d.symbol)?'chosen':''} onClick={()=>setSelected(selected.includes(d.symbol)?selected.filter(s=>s!==d.symbol):[...selected,d.symbol])}><i>{selected.includes(d.symbol)?'✓':'+'}</i><b>{d.symbol}</b><small>{d.observation_count.toLocaleString()} rows</small></button>) : <p>No validated datasets. Import CSVs on the Command Center first.</p>}</div>
      <label>PORTFOLIO WEIGHTS <span>Comma-separated in selected asset order; long-only and sum to 1.</span></label>
      <input value={weightsText} onChange={e=>setWeightsText(e.target.value)} placeholder={selected.map(()=> (1/Math.max(selected.length,1)).toFixed(2)).join(', ')} />
      <div className="field-row"><div><label>METHOD</label><select value={method} onChange={e=>setMethod(e.target.value)}><option value="historical_bootstrap">Historical bootstrap</option><option value="block_bootstrap">Block bootstrap</option><option value="gaussian">Gaussian Monte Carlo</option><option value="regime_switching">Regime switching HMM</option></select></div><div><label>CONFIDENCE</label><select value={confidence} onChange={e=>setConfidence(Number(e.target.value))}><option value={.95}>95%</option><option value={.99}>99%</option></select></div></div>
      {method==='block_bootstrap'&&<><label>CONTIGUOUS BLOCK SIZE <span>Must not exceed observed return history.</span></label><input type="number" min="1" max="252" value={blockSize} onChange={e=>setBlockSize(Number(e.target.value))}/></>}
      <div className="field-row three"><div><label>PATHS</label><input type="number" min="100" max="100000" value={paths} onChange={e=>setPaths(Number(e.target.value))}/></div><div><label>HORIZON · SESSIONS</label><input type="number" min="1" max="1000" value={horizon} onChange={e=>setHorizon(Number(e.target.value))}/></div><div><label>SEED</label><input type="number" value={seed} onChange={e=>setSeed(Number(e.target.value))}/></div></div>
      <div className="field-row"><div><label>INITIAL CAPITAL · INR</label><input type="number" min="1" value={capital} onChange={e=>setCapital(Number(e.target.value))}/></div><div><label>REBALANCING</label><select value={rebalancing} onChange={e=>setRebalancing(e.target.value as 'buy_and_hold'|'daily')}><option value="buy_and_hold">Buy and hold · fixed units</option><option value="daily">Daily target weight reset</option></select></div></div>
      {method==='regime_switching'&&<><label>CRISIS CORRELATION SENSITIVITY <span>Optional equicorrelation overlay for cross asset stress.</span></label><input type="number" min="-0.99" max="0.99" step="0.05" value={crisisCorrelation} onChange={e=>setCrisisCorrelation(e.target.value)} placeholder="Leave blank for regime baseline"/></>}
      <p className="method-note">Arithmetic daily returns, fixed initial weights and no transaction costs. Horizon terminal loss is initial capital less terminal value. Gaussian covariance stabilization is never silent.</p>
      {error && <div className="error-box">{error}</div>}
      <button className="run-button" disabled={busy || !selected.length || weights.length!==selected.length} onClick={start}>{busy?'SIMULATION RUNNING…':'RUN RISK EXPERIMENT'} <span>→</span></button>
      {job?.status==='failed' && <div className="error-box">Run failed: {job.error}</div>}
    </section>
    <section className="result-panel">
      <div className="panel-head"><div><span className="eyebrow">COMPUTED OUTPUT</span><h2>Experiment results</h2></div><span className="count">{job?.status?.toUpperCase() || 'AWAITING RUN'}</span></div>
      {job?.result ? <>
        <div className="metric-grid">{[['VaR',job.result.risk.var],['EXPECTED SHORTFALL',job.result.risk.expected_shortfall],['MEAN TERMINAL VALUE',job.result.risk.expected_terminal_value],['P(LOSS)',job.result.risk.probability_negative_return]].map(([k,v])=><div className="metric" key={String(k)}><small>{k}</small><b>{String(k).includes('P(')?`${(Number(v)*100).toFixed(2)}%`:`₹${Number(v).toLocaleString('en-IN',{maximumFractionDigits:0})}`}</b></div>)}</div>
        <div className="plot-wrap"><Plot data={job.result.sample_paths.map(path=>({x:path.map((_,i)=>i),y:path,type:'scatter',mode:'lines',line:{color:'rgba(0,214,160,.18)',width:1},showlegend:false,hoverinfo:'skip'})) as any} layout={{paper_bgcolor:'transparent',plot_bgcolor:'transparent',font:{color:'#91a1b0',size:10},margin:{l:55,r:15,t:20,b:42},xaxis:{title:{text:'Trading session'},gridcolor:'#202c35'},yaxis:{title:{text:'Portfolio value (INR)'},gridcolor:'#202c35'},height:300} as any} config={{displayModeBar:false,responsive:true}} />
          <p>Sample of up to 100 generated paths. Each path uses the selected backend model and recorded seed.</p></div>
        <div className="plot-wrap"><Plot data={[{x:job.result.terminal_values,type:'histogram',nbinsx:40,marker:{color:'#00d6a0',line:{color:'#08100e',width:1}},hovertemplate:'Terminal value: ₹%{x:,.0f}<br>Count: %{y}<extra></extra>'}] as any} layout={{paper_bgcolor:'transparent',plot_bgcolor:'transparent',font:{color:'#91a1b0',size:10},margin:{l:55,r:15,t:20,b:42},xaxis:{title:{text:'Terminal portfolio value (INR)'},gridcolor:'#202c35'},yaxis:{title:{text:'Simulated paths'},gridcolor:'#202c35'},height:260} as any} config={{displayModeBar:false,responsive:true}}/><p>Terminal outcomes from all completed simulation paths; VaR and expected shortfall use losses = initial less terminal capital.</p></div>
      </> : <div className="empty result-wait"><div className="empty-icon">∿</div><h3>{busy?'Computing requested experiment':'No completed experiment'}</h3><p>{busy?'The API is running the configured stochastic model.':'Choose validated data and run an experiment to see computed risk distributions here.'}</p></div>}
    </section>
  </div>
}
