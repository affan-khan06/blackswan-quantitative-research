import { useEffect, useState } from 'react'
import Plot from 'react-plotly.js'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
type Dataset = { symbol: string; observation_count: number }
type Experiment = { experiment_id: string; created_at: string; method: string; paths: number; horizon: number; result?: any }
type PageProps = { section: string; datasets: Dataset[] }

function PlotView({data, layout}: {data: any[]; layout: any}) {
  return <div className="plot-wrap"><Plot data={data} layout={{paper_bgcolor:'transparent',plot_bgcolor:'transparent',font:{color:'#91a1b0',size:10},margin:{l:58,r:15,t:18,b:45},height:330,...layout} as any} config={{displayModeBar:false,responsive:true}} /></div>
}
function Empty({title, body}: {title: string; body: string}) {
  return <div className="empty result-wait"><div className="empty-icon">∅</div><h3>{title}</h3><p>{body}</p></div>
}

export default function ResearchPages({section, datasets}: PageProps) {
  const [symbol, setSymbol] = useState(datasets[0]?.symbol || '')
  const [data, setData] = useState<any>(null)
  const [experiments, setExperiments] = useState<Experiment[]>([])
  const [selected, setSelected] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [event, setEvent] = useState('covid_crash_2020')
  const [weights, setWeights] = useState('')
  const [shocks, setShocks] = useState('')
  const [capital, setCapital] = useState(1000000)
  const [stress, setStress] = useState<any>(null)

  useEffect(() => { if (!symbol && datasets[0]) setSymbol(datasets[0].symbol) }, [datasets, symbol])
  useEffect(() => {
    setData(null); setError(''); setExperiments([]); setStress(null)
    if (section === 'Research Reports' || section === 'Distribution Analytics') {
      fetch(`${API}/experiments`).then(r=>r.ok?r.json():Promise.reject()).then((items: Experiment[])=>{
        setExperiments(items); if(section==='Distribution Analytics' && items[0]) setSelected(items[0].experiment_id)
      }).catch(()=>setError('Could not load persisted experiments.'))
    }
  }, [section])
  useEffect(() => {
    setData(null); setError('')
    if (!symbol || !['Regime Intelligence','Model Validation'].includes(section)) return
    const path = section==='Regime Intelligence' ? `research/regimes/${symbol}` : `validation/var/${symbol}?window=60&confidence=0.95`
    fetch(`${API}/${path}`).then(async r=>{const d=await r.json();if(!r.ok)throw new Error(d.detail||'Research request failed');return d}).then(setData).catch(e=>setError(e instanceof Error?e.message:'Research request failed'))
  }, [section, symbol])
  useEffect(() => {
    if(section!=='Distribution Analytics' || !selected) return
    fetch(`${API}/experiments/${selected}`).then(async r=>{const d=await r.json();if(!r.ok)throw new Error(d.detail||'Experiment not found');return d}).then(setData).catch(e=>setError(e instanceof Error?e.message:'Experiment not found'))
  }, [section, selected])
  const assetOptions = <select value={symbol} onChange={e=>setSymbol(e.target.value)}>{datasets.map(d=><option key={d.symbol} value={d.symbol}>{d.symbol} · {d.observation_count} rows</option>)}</select>

  if(section==='Research Reports') return <>
    <div className="section-heading"><div><span className="eyebrow">REPRODUCIBLE OUTPUTS</span><h2>Experiment archive</h2></div><span className="count">{experiments.length} EXPERIMENTS</span></div>
    {experiments.length ? <div className="report-list">{experiments.map(e=><div className="report-row" key={e.experiment_id}><div><b>{e.method.replace(/_/g,' ').toUpperCase()}</b><small>{e.experiment_id} · {new Date(e.created_at).toLocaleString()}</small></div><span>{e.paths.toLocaleString()} paths · {e.horizon} sessions</span><a href={`${API}/reports/${e.experiment_id}.pdf`}>DOWNLOAD PDF ↓</a></div>)}</div> : <Empty title="No experiment reports" body="Complete a simulation to create a provenance-linked PDF report. No sample reports are included." />}
  </>

  if(section==='Distribution Analytics') {
    const risk=data?.result?.risk
    return <>
      <div className="section-heading"><div><span className="eyebrow">SIMULATED OUTCOMES</span><h2>Terminal distribution</h2></div>{experiments.length>0&&<select className="experiment-select" value={selected} onChange={e=>setSelected(e.target.value)}>{experiments.map(e=><option key={e.experiment_id} value={e.experiment_id}>{e.method} · {e.experiment_id.slice(0,8)}</option>)}</select>}</div>
      {error?<div className="error-box">{error}</div>:!data?<Empty title="No experiment distributions" body="Run a simulation first; the distribution, loss quantiles, and path chart are loaded from its saved backend result." />: <>
        <div className="metric-grid">{[['VaR',risk?.var],['EXPECTED SHORTFALL',risk?.expected_shortfall],['MEDIAN TERMINAL VALUE',risk?.median_terminal_value],['P(LOSS)',`${(risk?.probability_negative_return*100).toFixed(2)}%`]].map(([k,v])=><div className="metric" key={String(k)}><small>{k}</small><b>{typeof v==='number'&&k!=='P(LOSS)'?`₹${v.toLocaleString('en-IN',{maximumFractionDigits:0})}`:String(v)}</b></div>)}</div>
        <PlotView data={[{x:data.result.terminal_values,type:'histogram',nbinsx:40,marker:{color:'#00d6a0'},name:'Terminal value'}]} layout={{xaxis:{title:{text:'Terminal portfolio value (INR)'},gridcolor:'#202c35'},yaxis:{title:{text:'Simulation paths'},gridcolor:'#202c35'}}}/>
        <PlotView data={data.result.sample_paths.map((p:number[])=>({x:p.map((_,i)=>i),y:p,type:'scatter',mode:'lines',line:{color:'rgba(0,214,160,.18)',width:1},showlegend:false,hoverinfo:'skip'}))} layout={{xaxis:{title:{text:'Trading session'},gridcolor:'#202c35'},yaxis:{title:{text:'Portfolio value (INR)'},gridcolor:'#202c35'}}}/>
      </>}
    </>
  }

  if(section==='Regime Intelligence') return <>
    <div className="section-heading"><div><span className="eyebrow">GAUSSIAN HIDDEN MARKOV MODEL</span><h2>Market regime inference</h2></div>{datasets.length?assetOptions:<span className="count">NO DATASET</span>}</div>
    {error?<div className="error-box">{error}</div>:!data?<Empty title={datasets.length?'Fitting regime model':'No market observations'} body={datasets.length?'The HMM is fitted to the selected history; states are labeled by their estimated volatility.':'Import market data to estimate regimes.'}/>:<>
      {data.warnings.length>0&&<div className="error-box">{data.warnings.join(' · ')}</div>}
      <div className="metric-grid">{Object.entries(data.regime_volatility).map(([k,v])=><div className="metric" key={k}><small>{k.replace(/_/g,' ').toUpperCase()} · DAILY VOL</small><b>{(Number(v)*100).toFixed(3)}%</b></div>)}</div>
      <PlotView data={[{x:data.timeline.map((x:any)=>x.date),y:data.timeline.map((x:any)=>x.probabilities[0]),type:'scatter',mode:'lines',name:'State 0',line:{color:'#00d6a0'}},{x:data.timeline.map((x:any)=>x.date),y:data.timeline.map((x:any)=>x.probabilities[1]),type:'scatter',mode:'lines',name:'State 1',line:{color:'#91a1b0'}},{x:data.timeline.map((x:any)=>x.date),y:data.timeline.map((x:any)=>x.probabilities[2]),type:'scatter',mode:'lines',name:'State 2',line:{color:'#ff5364'}}]} layout={{xaxis:{title:{text:'Session'},gridcolor:'#202c35'},yaxis:{title:{text:'Filtered state probability'},range:[0,1],gridcolor:'#202c35'},showlegend:true}}/>
      <p className="method-note">Probabilities use forward filtering so a date's state estimate does not use later observations. Raw state numbers are model identifiers; label mapping is returned by the model.</p>
    </>}
  </>

  if(section==='Model Validation') return <>
    <div className="section-heading"><div><span className="eyebrow">CHRONOLOGICAL ROLLING BACKTEST</span><h2>Historical VaR exceptions</h2></div>{datasets.length?assetOptions:<span className="count">NO DATASET</span>}</div>
    {error?<div className="error-box">{error}</div>:!data?<Empty title={datasets.length?'Calculating walk-forward VaR':'No market observations'} body={datasets.length?'Every VaR forecast uses only the previous 60 observed returns; violations are counted on the next session.':'Import market data to run the chronological backtest.'}/>:<>
      <div className="metric-grid">{[['OBSERVATIONS',data.backtest_observations],['VIOLATIONS',data.kupiec.exceptions],['EXPECTED VIOLATIONS',data.kupiec.expected_exceptions.toFixed(2)],['EXCEPTION RATE',`${(data.kupiec.exception_rate*100).toFixed(2)}%`],['KUPIEC P-VALUE',data.kupiec.p_value.toFixed(4)],['CHRISTOFFERSEN P',data.christoffersen.p_value.toFixed(4)]].map(([k,v])=><div className="metric" key={String(k)}><small>{k}</small><b>{v}</b></div>)}</div>
      <PlotView data={[{x:data.var.map((_:number,i:number)=>i),y:data.var,type:'scatter',mode:'lines',name:'Forecast VaR',line:{color:'#00d6a0'}},{x:data.realized_losses.map((_:number,i:number)=>i),y:data.realized_losses,type:'scatter',mode:'markers',name:'Observed loss',marker:{color:data.exception_flags.map((x:number)=>x?'#ff5364':'#91a1b0'),size:5}}]} layout={{xaxis:{title:{text:'Out-of-sample session'},gridcolor:'#202c35'},yaxis:{title:{text:'Loss (decimal return)'},gridcolor:'#202c35'},showlegend:true}}/>
      <p className="method-note">A low p-value is evidence against the tested coverage/independence null under the test assumptions; small samples have limited power.</p>
    </>}
  </>

  return <>
    <div className="section-heading"><div><span className="eyebrow">OBSERVED REPLAY + HYPOTHETICAL SHOCKS</span><h2>Stress test workspace</h2></div><span className="count">RESULTS FROM BACKEND</span></div>
    <div className="stress-grid"><section className="form-panel"><div className="panel-head"><h2>Historical event replay</h2></div><label>ASSET</label>{assetOptions}<label>EVENT WINDOW</label><select value={event} onChange={e=>setEvent(e.target.value)}><option value="global_financial_crisis_2008">2008 Global Financial Crisis</option><option value="covid_crash_2020">2020 COVID-19 crash</option><option value="global_tightening_2022">2022 global tightening</option><option value="india_election_2024">2024 Indian election result</option></select><button className="run-button" disabled={!symbol||busy} onClick={async()=>{setBusy(true);setError('');try{const q=new URLSearchParams({symbols:symbol,weights:'1',rebalancing:'buy_and_hold'});const r=await fetch(`${API}/stress/events/${event}?${q}`);const d=await r.json();if(!r.ok)throw new Error(d.detail);setStress(d)}catch(e){setError(e instanceof Error?e.message:'Stress replay failed')}finally{setBusy(false)}}}>{busy?'REPLAYING…':'REPLAY OBSERVATIONS →'}</button><p className="method-note">If the selected history does not cover the requested dates, the API returns an explicit coverage error.</p></section>
      <section className="form-panel"><div className="panel-head"><h2>Hypothetical asset shocks</h2></div><label>WEIGHTS <span>Order follows selected datasets</span></label><input value={weights} onChange={e=>setWeights(e.target.value)} placeholder="1.0"/><label>SHOCKS <span>Simple returns, e.g. -0.10 for -10%</span></label><input value={shocks} onChange={e=>setShocks(e.target.value)} placeholder="-0.10"/><label>INITIAL CAPITAL · INR</label><input type="number" value={capital} onChange={e=>setCapital(Number(e.target.value))}/><button className="run-button" disabled={busy||!weights||!shocks} onClick={async()=>{setBusy(true);setError('');try{const r=await fetch(`${API}/stress/hypothetical`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({weights:weights.split(',').map(Number),shocks:shocks.split(',').map(Number),initial_capital:capital})});const d=await r.json();if(!r.ok)throw new Error(d.detail);setStress(d)}catch(e){setError(e instanceof Error?e.message:'Stress scenario failed')}finally{setBusy(false)}}}>CALCULATE SHOCK →</button></section></div>
    {error&&<div className="error-box">{error}</div>}{stress&&<div className="stress-result"><span className="eyebrow">{stress.scenario_type?.toUpperCase()}</span><div className="metric-grid">{Object.entries(stress).filter(([k,v])=>typeof v==='number'&&!k.includes('asset')).map(([k,v])=><div className="metric" key={k}><small>{k.replace(/_/g,' ').toUpperCase()}</small><b>{k.includes('return')?`${(Number(v)*100).toFixed(2)}%`:`₹${Number(v).toLocaleString('en-IN',{maximumFractionDigits:0})}`}</b></div>)}</div></div>}
  </>
}
