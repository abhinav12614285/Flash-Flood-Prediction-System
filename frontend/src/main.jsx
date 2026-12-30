import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { MapContainer, TileLayer, CircleMarker, Tooltip, useMap, ZoomControl, ScaleControl } from 'react-leaflet';
import { Activity, AlertTriangle, Bell, Check, ChevronRight, ChevronDown, Droplets, Map as MapIcon, MapPin, Radio, RefreshCw, Satellite, ShieldCheck, Waves, X, Database, LocateFixed, Mountain, Play, Square, Search, ZoomIn } from 'lucide-react';
import 'leaflet/dist/leaflet.css';
import './style.css';
import demo from './data/villages.json';

const levels = ['Green', 'Yellow', 'Orange', 'Red'];
const names = { Green: 'Low risk', Yellow: 'Watch', Orange: 'Elevated', Red: 'High risk' };
const colors = { Green: '#21845c', Yellow: '#bd8c0b', Orange: '#d66a22', Red: '#c63843' };
const imageryUrl = 'https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
const labelsUrl = 'https://services.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}';
const imageryCredit = 'Imagery &copy; <a href="https://www.esri.com/">Esri</a> and its data providers';
const formatTime = value => value ? new Date(value).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—';
const stages = ['Baseline conditions', 'Rainfall increasing', 'Heavy rainfall', 'Peak rainfall'];
const levelFor = score => score >= 80 ? 'Red' : score >= 60 ? 'Orange' : score >= 40 ? 'Yellow' : 'Green';
const rainBands = [
  {label:'0–<20 mm', color:'#8ac7df', max:20}, {label:'20–<40 mm', color:'#379ac8', max:40},
  {label:'40–<70 mm', color:'#3469b0', max:70}, {label:'70+ mm', color:'#633b91', max:Infinity},
];
const soilBands = [
  {label:'0–<25%', color:'#c99a61', max:25}, {label:'25–<50%', color:'#a9bb79', max:50},
  {label:'50–<75%', color:'#369c96', max:75}, {label:'75–100%', color:'#186471', max:Infinity},
];
const bandFor = (value, bands) => value == null || !Number.isFinite(Number(value)) ? null : bands.find(b => Number(value) < b.max);
const metricColor = (v, metric) => metric === 'Risk' ? colors[v.risk_level] :
  bandFor(metric === 'Rainfall' ? v.rainfall_mm : v.soil_moisture, metric === 'Rainfall' ? rainBands : soilBands)?.color ?? '#849399';
const metricText = (v, metric) => metric === 'Risk' ? `${v.risk_level} · ${v.score}/100` :
  metric === 'Rainfall' ? `${v.rainfall_mm ?? '—'} mm rain` : `${v.soil_moisture ?? '—'}% soil moisture`;
const advisories = {
  Green: { severity:'Low', title:'Low risk', message:'Current forecast indicates low flood potential. Continue routine monitoring.' },
  Yellow: { severity:'Watch', title:'Watch conditions', message:'Flood potential is increased. Monitor rainfall and official weather updates closely.' },
  Orange: { severity:'High', title:'High risk', message:'Elevated flood potential. Review local preparedness and follow official advisories.' },
  Red: { severity:'Severe', title:'Severe risk', message:'Very high flood potential. Follow official emergency guidance and avoid flood-prone areas.' },
};

function RiskAdvisory({ level, village, compact = false }) {
  const advisory = advisories[level];
  if (!advisory) return null;
  const Icon = level === 'Green' ? ShieldCheck : level === 'Yellow' ? Activity : AlertTriangle;
  return <div className={`risk-advisory ${level.toLowerCase()} ${compact ? 'compact' : ''}`} role="status">
    <span className="advisory-icon"><Icon size={19}/></span>
    <div><strong>{advisory.title}{village ? ` · ${village}` : ' · District outlook'}</strong>
      <p>{advisory.message}</p><small>Prototype advisory · {advisory.severity} severity</small></div>
  </div>;
}

function scenarioVillage(v, step, index) {
  const score = Math.min(98, Math.round(12 + (index * 7 % 25) + step * (12 + index * 3 % 13)));
  const risk_level = levelFor(score);
  const reason = risk_level === 'Red' ? 'Intense simulated rainfall' : risk_level === 'Orange' ? 'Increasing simulated rainfall' : 'Moderate simulated rainfall';
  return { ...v, score, risk_level, source: 'simulated', rainfall_mm: Math.round(score * 1.4),
    soil_moisture: Math.round(Math.min(95, 20 + score * 0.7)),
    top_reasons: [reason, 'Illustrative terrain susceptibility'] };
}

function MapFocus({ selected, reset }) {
  const map = useMap();
  useEffect(() => {
    const wide = window.matchMedia('(min-width: 851px)').matches;
    if (reset) map.fitBounds([[30.08,79.03],[30.69,79.85]], {
      paddingTopLeft: [24,24], paddingBottomRight: [wide ? 360 : 24,24], maxZoom: 11
    });
  }, [map, reset]);
  useEffect(() => {
    if (selected) map.panInside([selected.lat, selected.lon], {
      paddingTopLeft: [45,45], paddingBottomRight: [window.matchMedia('(min-width: 851px)').matches ? 360 : 45,45]
    });
  }, [map, selected]);
  return null;
}

function RiskMap({ villages, selected, onSelect, filter, setFilter, alerts, readings }) {
  const [mode, setMode] = useState('Satellite');
  const [metric, setMetric] = useState('Risk');
  const [labels, setLabels] = useState(true);
  const [tileStatus, setTileStatus] = useState('loading');
  const [attempt, setAttempt] = useState(0);
  const loaded = useRef(false);
  const mapRef = useRef(null);
  const monitorRef = useRef(null);
  useEffect(() => { if (monitorRef.current) monitorRef.current.scrollTop = 0; }, [selected?.id]);
  const [reset, setReset] = useState(1);
  const highestRisk = [...villages].sort((a,b) => levels.indexOf(b.risk_level)-levels.indexOf(a.risk_level))[0]?.risk_level;
  const changeMode = next => {
    if (next === mode) return;
    loaded.current = false;
    setTileStatus('loading');
    setMode(next);
  };
  const tileEvents = useMemo(() => ({
    loading: () => { loaded.current = false; },
    tileload: () => { loaded.current = true; setTileStatus('ready'); },
    load: () => setTileStatus(loaded.current ? 'ready' : 'error'),
  }), []);
  const selectMarker = village => {
    onSelect(village);
    if (window.matchMedia('(max-width: 850px)').matches) {
      monitorRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };
  const zoomToVillage = () => {
    if (selected && mapRef.current) {
      mapRef.current.flyTo([selected.lat, selected.lon], 13);
      if (window.matchMedia('(max-width: 850px)').matches) mapRef.current.getContainer().scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  };
  const selectFromBulletin = village => {
    onSelect(village);
    mapRef.current?.getContainer().scrollIntoView({ behavior:'smooth', block:'center' });
  };
  return <section className="panel map-panel">
    <div className="panel-heading map-heading">
      <div><div className="section-kicker"><MapPin size={14}/> GEOGRAPHIC VIEW</div><h2>Village risk map</h2></div>
      <div className="map-tools"><div className="metric-control" aria-label="Map data layer">
        <span>Show</span>{['Risk','Rainfall','Soil'].map(m => <button key={m} aria-pressed={metric === m} onClick={() => setMetric(m)}>{m}</button>)}
      </div><div className="map-modes" aria-label="Map basemap">
        <button aria-pressed={mode === 'Satellite'} onClick={() => changeMode('Satellite')}><Satellite size={15}/> Satellite</button>
        <button aria-pressed={mode === 'Street'} onClick={() => changeMode('Street')}><MapIcon size={15}/> Street</button>
      </div></div>
    </div>
    {highestRisk && <div className="district-advisory"><RiskAdvisory level={highestRisk} compact/></div>}
    <div className="map-stage">
    <div className="map-wrap">
      <MapContainer ref={mapRef} center={[30.4,79.43]} zoom={9} maxZoom={19} zoomControl={false} className="risk-map">
        <TileLayer key={`${mode}-${attempt}`} url={mode === 'Satellite' ? imageryUrl : 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'}
          attribution={mode === 'Satellite' ? imageryCredit : '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}
          maxNativeZoom={19} maxZoom={19} eventHandlers={tileEvents}/>
        {mode === 'Satellite' && labels && <TileLayer url={labelsUrl} attribution="Labels &copy; Esri" zIndex={2} maxZoom={19}/>}
        <ZoomControl position="bottomleft" />
        <ScaleControl position="bottomleft" imperial={false}/>
        <MapFocus selected={selected} reset={reset}/>
        {villages.map(v => <CircleMarker key={v.id} center={[v.lat,v.lon]} radius={selected?.id === v.id ? 12 : 8}
          pathOptions={{ color: '#fff', weight: selected?.id === v.id ? 4 : 2.5, fillColor: metricColor(v, metric), fillOpacity: 1 }}
          eventHandlers={{ click: () => selectMarker(v) }}>
          <Tooltip direction="top" offset={[0,-8]}>{v.name} · {metricText(v, metric)}</Tooltip>
        </CircleMarker>)}
      </MapContainer>
      <button className="map-reset" title="Reset map view" aria-label="Reset map view" onClick={() => setReset(n => n+1)}><LocateFixed size={18}/></button>
      {mode === 'Satellite' && <button className="map-labels" aria-pressed={labels} onClick={() => setLabels(!labels)}>Labels {labels ? 'on' : 'off'}</button>}
      {tileStatus === 'error' && <div className="map-notice" role="status">Map imagery could not be loaded. Check your connection. <button onClick={() => { loaded.current = false; setTileStatus('loading'); setAttempt(n => n+1); }}>Retry</button></div>}
    </div>
    <div className="map-monitor" ref={monitorRef} aria-label="Village monitoring">
      <VillageMonitor villages={villages} selected={selected} onSelect={selectMarker} filter={filter} setFilter={setFilter}
        alerts={alerts} readings={readings} onZoom={zoomToVillage}/>
    </div>
    </div>
  <div className="legend"><span className="legend-title">{metric === 'Risk' ? 'Risk level' : metric === 'Rainfall' ? 'Rainfall (prototype bands)' : 'Soil moisture (prototype bands)'}</span>
    {(metric === 'Risk' ? levels.map(l => ({label:l,color:colors[l]})) : metric === 'Rainfall' ? rainBands : soilBands).map(b => <span key={b.label}><i style={{background:b.color}}/>{b.label}</span>)}
    {metric !== 'Risk' && <span><i style={{background:'#849399'}}/>No data</span>}
  </div>
  <RainfallBulletin villages={villages} onSelect={selectFromBulletin}/>
  </section>;
}

function RainfallBulletin({ villages, onSelect }) {
  const values = villages.filter(v => v.rainfall_mm != null && Number.isFinite(Number(v.rainfall_mm)) && Number(v.rainfall_mm) >= 0);
  const ranked = [...values].sort((a,b) => b.rainfall_mm-a.rainfall_mm);
  const maximum = ranked[0]?.rainfall_mm ?? 0;
  const mean = values.length ? values.reduce((sum,v) => sum+Number(v.rainfall_mm),0)/values.length : null;
  const distribution = rainBands.map(b => ({...b, count:values.filter(v => bandFor(v.rainfall_mm,rainBands)?.label === b.label).length}));
  return <section className="rain-bulletin" aria-label="Rainfall bulletin">
    <div className="bulletin-heading"><div><div className="section-kicker"><Droplets size={14}/> WEATHER BULLETIN</div>
      <h2>Village rainfall distribution</h2><p className="muted">Rainfall values from the current village forecasts. Select a bar to inspect its location.</p></div>
      <span className="bulletin-count">{values.length} of {villages.length} villages</span></div>
    {values.length ? <div className="bulletin-grid"><div className="distribution-card"><h3>Rainfall bands</h3>
      <div className="distribution-strip" aria-label="Distribution of villages by rainfall band">{distribution.filter(b => b.count).map(b =>
        <span key={b.label} style={{width:`${b.count/values.length*100}%`,background:b.color}} title={`${b.label}: ${b.count} villages`}/>)}</div>
      {distribution.map(b => <div className="distribution-row" key={b.label}><span><i style={{background:b.color}}/>{b.label}</span><strong>{b.count}</strong></div>)}
      <div className="rain-mean"><span>Village mean</span><strong>{mean.toFixed(1)} mm</strong></div></div>
      <div className="rain-chart"><h3>Highest rainfall values</h3><div className="chart-rows">{ranked.slice(0,6).map(v =>
        <button className="chart-row" key={v.id} onClick={() => onSelect(v)}><span className="chart-name">{v.name}</span>
          <span className="chart-track"><i style={{width:`${maximum ? v.rainfall_mm/maximum*100 : 0}%`,background:bandFor(v.rainfall_mm,rainBands)?.color}}/></span>
          <strong>{v.rainfall_mm} <small>mm</small></strong></button>)}</div></div></div>
      : <p className="empty">Rainfall values are unavailable for the current forecasts.</p>}
    <p className="bulletin-footnote">Prototype visualization · Bands are for display. Rainfall accumulation periods depend on the forecast source.</p>
  </section>;
}

function Summary({ villages, filter, setFilter }) {
  return <div className="summary-grid">{levels.map((level, i) => {
    const count = villages.filter(v => v.risk_level === level).length;
    const Icon = [ShieldCheck, Activity, AlertTriangle, Radio][i];
    return <button key={level} className={`summary-card ${level.toLowerCase()} ${filter === level ? 'active' : ''}`} onClick={() => setFilter(filter === level ? 'All' : level)}>
      <span className="summary-top"><span className="risk-icon"><Icon size={20}/></span><span className="level-tag">{level}</span></span>
      <span className="summary-bottom"><strong>{count}</strong><span>{names[level]}<small>Villages</small></span></span>
    </button>;
  })}</div>;
}

function VillageMonitor({ villages, selected, onSelect, filter, setFilter, alerts, readings, onZoom }) {
  const [expanded, setExpanded] = useState(false);
  const [query, setQuery] = useState('');
  const list = [...villages].filter(v => (filter === 'All' || v.risk_level === filter) &&
    `${v.name} ${v.id}`.toLowerCase().includes(query.toLowerCase().trim())).sort((a,b) => b.score-a.score);
  const villageAlerts = alerts.filter(a => a.village_id === selected?.id || a.id === `demo-${selected?.id}`);
  const reading = readings.find(r => r.village_id === selected?.id);
  return <section className="panel village-monitor">
    <div className="monitor-title"><div className="section-kicker"><Activity size={14}/> VILLAGE MONITOR</div>
      <h2>{selected?.name ?? 'Select a village'}</h2>
      <p className="muted">{selected ? `Village ID ${selected.id}` : 'Click a map marker to view statistics.'}</p></div>
    {selected && <>
      <div className="monitor-section advisory-section"><RiskAdvisory level={selected.risk_level} village={selected.name}/></div>
      <div className="monitor-section score-section"><div className="score-line"><span className={`pill ${selected.risk_level.toLowerCase()}`}>{selected.risk_level} risk</span>
        <strong style={{color:colors[selected.risk_level]}}>{selected.score}<small> / 100</small></strong></div>
        <div className="score-track"><i style={{width:`${Math.max(0,Math.min(100,selected.score))}%`,background:colors[selected.risk_level]}}/></div>
        <span className="muted">Risk score</span></div>
      <div className="monitor-section"><h3>Forecast statistics</h3>
        <div className="stat-grid"><div><Droplets size={16}/><strong>{selected.rainfall_mm ?? '—'} <small>mm</small></strong><span>Rainfall</span></div>
          <div><Mountain size={16}/><strong>{selected.soil_moisture ?? '—'} <small>%</small></strong><span>Soil moisture</span></div></div>
        <dl className="monitor-facts"><div><dt>Forecast time</dt><dd>{formatTime(selected.forecast_time)}</dd></div>
          <div><dt>Data source</dt><dd>{selected.source}</dd></div>
          <div><dt>Latitude</dt><dd>{Number(selected.lat).toFixed(4)}°</dd></div>
          <div><dt>Longitude</dt><dd>{Number(selected.lon).toFixed(4)}°</dd></div></dl>
      </div>
      <div className="monitor-section"><h3>Risk reasons</h3><ul className="reason-list">{selected.top_reasons.map((r,i) => <li key={`${r}-${i}`}>{r}</li>)}</ul></div>
      <div className="monitor-section"><h3>Monitoring activity</h3>
        <dl className="monitor-facts"><div><dt>Recorded alerts</dt><dd>{villageAlerts.length}</dd></div>
          <div><dt>Unacknowledged</dt><dd>{villageAlerts.filter(a => !a.acknowledged).length}</dd></div></dl>
        {villageAlerts[0] && <p className="monitor-note">Latest alert · {villageAlerts[0].message} · {villageAlerts[0].delivery} · {formatTime(villageAlerts[0].created_at)}</p>}
        {reading ? <p className="monitor-note">Latest simulated sensor reading · {reading.rainfall_mm} mm rain, {reading.soil_moisture}% soil · {formatTime(reading.recorded_at)}</p>
          : <p className="monitor-note">No sensor readings recorded.</p>}
      </div>
      <div className="monitor-section"><button className="outline small zoom-village" onClick={onZoom}><ZoomIn size={15}/> Zoom to village</button></div>
    </>}
    <div className="monitor-section browse-section"><button className="browse-toggle" aria-expanded={expanded || filter !== 'All'} onClick={() => {
      if (filter !== 'All') { setFilter('All'); setExpanded(false); } else setExpanded(!expanded);
    }}><span>Browse villages ({villages.length})</span><ChevronDown size={16} className={expanded || filter !== 'All' ? 'rotated' : ''}/></button>
      {(expanded || filter !== 'All') && <>
        {filter !== 'All' && <button className="filter-chip" onClick={() => setFilter('All')}>{filter} only <X size={13}/></button>}
        <label className="village-search"><Search size={15}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Find a village" aria-label="Find a village"/></label>
        <div className="monitor-list">{list.map(v => <button key={v.id} className={`watch-row ${selected?.id === v.id ? 'selected' : ''}`} onClick={() => { onSelect(v); setExpanded(false); }}>
          <span className="row-name"><strong>{v.name}</strong><small><i style={{background:colors[v.risk_level]}}/>{v.risk_level} risk</small></span>
          <span className="row-score" style={{color:colors[v.risk_level]}}>{v.score}</span><ChevronRight size={15} className="row-chevron"/>
        </button>)}{!list.length && <p className="empty">No matching villages.</p>}</div>
      </>}
    </div>
  </section>;
}

function AlertsView({ alerts, acknowledge }) {
  const [expanded, setExpanded] = useState(false);
  const pending = alerts.filter(a => !a.acknowledged).length;
  return <section className="panel full-panel overview-alerts"><div className="panel-heading alert-heading"><div><div className="section-kicker"><Bell size={14}/> EARLY WARNINGS</div><h2>Alert activity</h2><p className="muted">Review and acknowledge recorded risk escalations.</p></div>
    <span className="bulletin-count">{pending} unacknowledged</span></div>
    <div className="table-scroll"><table><thead><tr><th>Village</th><th>Risk</th><th>Message</th><th>Delivery</th><th>Created</th><th>Status</th></tr></thead>
      <tbody>{(expanded ? alerts : alerts.slice(0,5)).map(a => <tr key={a.id}><td><strong>{a.village_name}</strong></td><td><span className={`pill ${a.risk_level.toLowerCase()}`}>{a.risk_level}</span></td><td>{a.message}</td><td>{a.delivery}</td><td>{formatTime(a.created_at)}</td><td>{a.acknowledged ? <span className="ack"><Check size={15}/> Acknowledged</span> : <button className="outline small" onClick={() => acknowledge(a.id)}>Acknowledge</button>}</td></tr>)}</tbody></table></div>
    {!alerts.length && <p className="empty">No alerts have been recorded.</p>}
    {alerts.length > 5 && <button className="text-button alert-more" onClick={() => setExpanded(!expanded)}>{expanded ? 'Show recent alerts' : `View all ${alerts.length} alerts`} <ChevronDown size={16}/></button>}
  </section>;
}

function FeedView({ villages, readings }) {
  return <><section className="panel full-panel"><div className="panel-heading"><div className="section-kicker"><Database size={14}/> DATA PIPELINE</div><h2>Forecast records</h2><p className="muted">Latest stored forecast for each village.</p></div>
    <div className="table-scroll"><table><thead><tr><th>Village</th><th>Risk</th><th>Score</th><th>Rain (mm)</th><th>Soil moisture (%)</th><th>Source</th></tr></thead>
      <tbody>{villages.map(v => <tr key={v.id}><td><strong>{v.name}</strong></td><td><span className={`pill ${v.risk_level.toLowerCase()}`}>{v.risk_level}</span></td><td>{v.score}</td><td>{v.rainfall_mm ?? '—'}</td><td>{v.soil_moisture ?? '—'}</td><td>{v.source}</td></tr>)}</tbody></table></div></section>
    <section className="panel full-panel lower"><div className="panel-heading"><div className="section-kicker"><Radio size={14}/> SIMULATOR</div><h2>Sensor readings</h2></div>
      {readings.length ? <div className="table-scroll"><table><thead><tr><th>Village</th><th>Rain (mm)</th><th>Soil moisture (%)</th><th>Recorded</th></tr></thead><tbody>{readings.map(r => <tr key={r.id}><td>{r.village_name}</td><td>{r.rainfall_mm}</td><td>{r.soil_moisture}</td><td>{formatTime(r.recorded_at)}</td></tr>)}</tbody></table></div> : <p className="empty">No readings yet. Run the sensor simulator to populate this feed.</p>}</section></>;
}

function App() {
  const [tab, setTab] = useState('Overview');
  const [storedVillages, setVillages] = useState(demo);
  const [alerts, setAlerts] = useState([]);
  const [readings, setReadings] = useState([]);
  const [online, setOnline] = useState(false);
  const [busy, setBusy] = useState(false);
  const [selectedId, setSelectedId] = useState('CH-003');
  const [filter, setFilter] = useState('All');
  const [step, setStep] = useState(null);
  const [demoAcks, setDemoAcks] = useState([]);
  useEffect(() => {
    if (step === null || step >= stages.length - 1) return;
    const timer = setTimeout(() => setStep(n => n + 1), 3500);
    return () => clearTimeout(timer);
  }, [step]);
  const villages = useMemo(() => step === null ? storedVillages : storedVillages.map((v, i) => scenarioVillage(v, step, i)), [storedVillages, step]);
  const visibleAlerts = useMemo(() => step === null ? alerts : villages.filter(v => ['Orange','Red'].includes(v.risk_level)).map(v => ({
    id: `demo-${v.id}`, village_id: v.id, village_name: v.name, risk_level: v.risk_level, message: `${v.name}: ${v.risk_level} risk. ${v.top_reasons[0]}.`,
    delivery: 'scenario preview', created_at: v.forecast_time, acknowledged: demoAcks.includes(v.id) ? 1 : 0
  })), [step, alerts, villages, demoAcks]);
  const refresh = useCallback(async () => {
    setBusy(true);
    try {
      const responses = await Promise.all(['/api/villages','/api/alerts','/api/readings'].map(p => fetch(p)));
      if (responses.some(r => !r.ok)) throw new Error('API unavailable');
      const [v,a,r] = await Promise.all(responses.map(res => res.json()));
      setVillages(v); setAlerts(a); setReadings(r); setOnline(true);
    } catch { setOnline(false); }
    finally { setBusy(false); }
  }, []);
  useEffect(() => { refresh(); const timer = setInterval(refresh, 60000); return () => clearInterval(timer); }, [refresh]);
  const selected = useMemo(() => villages.find(v => v.id === selectedId), [villages, selectedId]);
  const select = v => setSelectedId(v.id);
  const acknowledge = async id => {
    if (typeof id === 'string' && id.startsWith('demo-')) { setDemoAcks(a => [...a, id.slice(5)]); return; }
    try { const res = await fetch(`/api/alerts/${id}/acknowledge`, {method:'POST'}); if (!res.ok) throw new Error(); await refresh(); }
    catch { setOnline(false); }
  };
  return <>
    <header className="topbar"><div className="top-inner">
      <div className="brand"><span className="brand-mark"><Waves size={26} strokeWidth={2.4}/></span><span>FloodWatch<small>RISK MONITOR</small></span></div>
      <nav aria-label="Main navigation">{['Overview','Data feed'].map(t => <button key={t} className={tab === t ? 'nav-active' : ''} onClick={() => setTab(t)}>{t}</button>)}</nav>
      <div className="prototype"><i/> Prototype mode</div>
    </div></header>
    <main>
      <div className="intro"><div><div className="eyebrow"><MapPin size={15}/> CHAMOLI DISTRICT, UTTARAKHAND</div>
        <h1>{tab === 'Overview' ? 'Flood risk overview' : 'Data feed'}</h1>
        <p>{tab === 'Overview' ? 'Village-level risk forecasts and early warning signals.' : 'Inspect forecast records and simulated sensor inputs.'}</p></div>
        <div className="intro-actions"><button className="outline refresh" onClick={refresh} disabled={busy}><RefreshCw size={16} className={busy ? 'spin' : ''}/> {busy ? 'Refreshing' : 'Refresh data'}</button>
          <button className="primary" onClick={() => { setStep(step === null ? 0 : null); setDemoAcks([]); setFilter('All'); setTab('Overview'); }}>
            {step === null ? <Play size={16}/> : <Square size={15}/>} {step === null ? 'Run demo' : 'Stop demo'}</button></div></div>
      <div className="mode-banner"><span className="mode-dot"/><span><strong>{step !== null ? 'Scenario replay' : online ? 'API connected' : 'Local demo preview'}</strong> · {step !== null ? `Step ${step + 1} of ${stages.length} · ${stages[step]} · Synthetic data only` : online ? 'Prototype forecasts and simulated inputs' : 'Showing bundled example forecasts. Start the API to enable live updates.'}</span></div>
      {tab === 'Overview' && <><Summary villages={villages} filter={filter} setFilter={setFilter}/>
        <RiskMap villages={villages} selected={selected} onSelect={select} filter={filter} setFilter={setFilter} alerts={visibleAlerts} readings={readings}/>
          <AlertsView alerts={visibleAlerts} acknowledge={acknowledge}/>
        </>}
      {tab === 'Data feed' && <FeedView villages={villages} readings={readings}/>}
      <footer><span><Waves size={16}/> FloodWatch prototype</span><span>For demonstration only · Not for public warnings</span></footer>
    </main>
  </>;
}

createRoot(document.getElementById('root')).render(<App/>);
