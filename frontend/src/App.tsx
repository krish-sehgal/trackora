import { useEffect, useState } from 'react'
import './App.css'
import { fetchReports, mediaUrl } from './api'
import type { ApiReport } from './api'

type Report={id:string;location:string;area:string;time:string;date:string;severity:'High'|'Medium'|'Low';status:'New'|'In review'|'Assigned';image:string;reporter:string;coordinates:string;description:string;pos:{left:string;top:string}}
const FALLBACK_IMAGE='https://images.unsplash.com/photo-1621264280785-5e00b9a738d6?auto=format&fit=crop&w=900&q=85'

function relativeTime(iso:string){
  const seconds=Math.max(0,Math.floor((Date.now()-new Date(iso).getTime())/1000))
  if(seconds<60) return 'Just now'
  const minutes=Math.floor(seconds/60)
  if(minutes<60) return `${minutes} min ago`
  const hours=Math.floor(minutes/60)
  if(hours<24) return `${hours} hr ago`
  return `${Math.floor(hours/24)} d ago`
}

function formatDate(iso:string){
  return new Date(iso).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})
}

function toReport(r:ApiReport):Report{
  const{latitude,longitude}=r
  const hasCoordinates=latitude!==null&&longitude!==null
  const coordinates=hasCoordinates
    ? `${Math.abs(latitude).toFixed(4)}° ${latitude>=0?'N':'S'}, ${Math.abs(longitude).toFixed(4)}° ${longitude>=0?'E':'W'}`
    : 'Location not captured'
  return {
    id:`PT-${String(r.id).padStart(4,'0')}`,
    location:hasCoordinates?coordinates:'Road clip',
    area:'AI detection',
    time:relativeTime(r.created_at),
    date:formatDate(r.created_at),
    severity:r.severity,
    status:'New',
    image:mediaUrl(r.thumbnail_url)??FALLBACK_IMAGE,
    reporter:'Trackora AI • Mobile',
    coordinates,
    description:`${r.potholes_detected} candidate pothole${r.potholes_detected===1?'':'s'} across ${r.frames_analyzed} frames.`,
    pos:{left:`${20+(r.id*37)%60}%`,top:`${28+(r.id*53)%48}%`},
  }
}

function Icon({n,s=20}:{n:string;s?:number}){const p:Record<string,React.ReactNode>={grid:<><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,map:<><path d="m9 18-6 3V5l6-3 6 3 6-3v16l-6 3-6-3Z"/><path d="M9 2v16M15 5v16"/></>,file:<><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8M8 17h6"/></>,chart:<><path d="M3 3v18h18"/><path d="m7 16 4-5 3 3 5-7"/></>,settings:<><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-2.12 2.12-.06-.06a1.7 1.7 0 0 0-1.88-.34 1.7 1.7 0 0 0-1 1.55V20h-3v-.1a1.7 1.7 0 0 0-1-1.55A1.7 1.7 0 0 0 8.86 19l-.06.06-2.12-2.12.06-.06A1.7 1.7 0 0 0 7.08 15a1.7 1.7 0 0 0-1.55-1H5v-3h.1a1.7 1.7 0 0 0 1.55-1 1.7 1.7 0 0 0-.34-1.88l-.06-.06 2.12-2.12.06.06A1.7 1.7 0 0 0 10.3 6.34a1.7 1.7 0 0 0 1-1.55V4h3v.1a1.7 1.7 0 0 0 1 1.55A1.7 1.7 0 0 0 17.14 6l.06-.06 2.12 2.12-.06.06A1.7 1.7 0 0 0 18.92 10a1.7 1.7 0 0 0 1.55 1H21v3h-.1a1.7 1.7 0 0 0-1.5 1Z"/></>,bell:<><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/></>,search:<><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></>,filter:<><path d="M4 5h16M7 12h10M10 19h4"/></>,pin:<><path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></>,arrow:<><path d="M19 12H5M12 5l-7 7 7 7"/></>,more:<><circle cx="5" cy="12" r="1" fill="currentColor"/><circle cx="12" cy="12" r="1" fill="currentColor"/><circle cx="19" cy="12" r="1" fill="currentColor"/></>,calendar:<><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/></>,clock:<><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,user:<><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></>,check:<path d="m5 12 4 4L19 6"/>};return <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{p[n]}</svg>}
function Badge({v}:{v:string}){return <span className={'badge '+v.toLowerCase().replace(' ','-')}>{v}</span>}
function Sidebar(){return <aside className="sidebar"><div className="brand"><span className="brand-mark"><span/></span><b>RoadWatch</b></div><nav><button className="active"><Icon n="grid"/>Dashboard</button><button><Icon n="map"/>Live Map</button><button><Icon n="file"/>Reports <span className="nav-count">24</span></button><button><Icon n="chart"/>Analytics</button></nav><div className="side-bottom"><button><Icon n="settings"/>Settings</button><div className="help"><div>?</div><span><b>Need help?</b><small>Visit support center</small></span></div><div className="profile"><div className="avatar">AK</div><span><b>Arjun Kumar</b><small>City Administrator</small></span><Icon n="more" s={18}/></div></div></aside>}
function Map({reports,selected,onSelect}:{reports:Report[];selected:Report;onSelect:(r:Report)=>void}){return <div className="map"><div className="map-label top">BENGALURU EAST</div><div className="map-label bottom">KORAMANGALA</div><div className="road r1"/><div className="road r2"/><div className="road r3"/><div className="road r4"/><div className="road r5"/><div className="lake"/><div className="green g1"/><div className="green g2"/><div className="map-tools"><button>+</button><button>âˆ’</button><button>â—Ž</button></div>{reports.map(r=><button key={r.id} onClick={()=>onSelect(r)} className={'map-pin '+(selected.id===r.id?'selected':'')} style={r.pos}><Icon n="pin" s={26}/></button>)}<div className="map-card"><div className="map-card-img" style={{backgroundImage:`url(${selected.image})`}}/><div><span className="tiny-id">{selected.id} <Badge v={selected.severity}/></span><b>{selected.location}</b><small><Icon n="clock" s={13}/>{selected.time}</small></div></div></div>}
function Dashboard({reports,open}:{reports:Report[];open:(r:Report)=>void}){const[selectedId,setSelectedId]=useState(reports[0].id);const selected=reports.find(r=>r.id===selectedId)??reports[0];const[q,setQ]=useState('');const highCount=reports.filter(r=>r.severity==='High').length;const list=reports.filter(r=>(r.location+r.id).toLowerCase().includes(q.toLowerCase()));return <main className="content"><header className="topbar"><div><h1>Good morning, Arjun <span>ðŸ‘‹</span></h1><p>Hereâ€™s whatâ€™s happening on Bengaluruâ€™s roads today.</p></div><div className="header-actions"><button className="icon-btn notification"><Icon n="bell"/><i/></button><button className="date-btn"><Icon n="calendar"/>Oct 19, 2026 <span>âŒ„</span></button></div></header><section className="stats">{[['Reports stored',String(reports.length),'â†‘ 18.4%','purple','file'],['High severity',String(highCount),'â†‘ 2','red','pin'],['Resolved this week','67','â†‘ 12.6%','green','check'],['Avg. response time','4.2 hrs','â†“ 0.8 hrs','amber','clock']].map((x,i)=><article key={x[0]}><div className="stat-head"><span>{x[0]}</span><div className={'stat-icon '+x[3]}><Icon n={x[4]}/></div></div><strong>{x[1]}</strong><small className={i===1?'down':'up'}>{x[2]} <em>vs. {i<2?'yesterday':'last week'}</em></small></article>)}</section><section className="section"><div className="section-title"><div><h2>Live pothole map</h2><p><i className="live-dot"/>{reports.length} active report{reports.length===1?'':'s'} in your area</p></div><button className="outline-btn">View full map <span>â†’</span></button></div><Map reports={reports} selected={selected} onSelect={r=>setSelectedId(r.id)}/></section><section className="section"><div className="section-title"><div><h2>Recent reports</h2><p>Latest potholes detected across the city</p></div><button className="outline-btn">View all reports <span>â†’</span></button></div><div className="report-controls"><div className="search"><Icon n="search" s={18}/><input value={q} onChange={e=>setQ(e.target.value)} placeholder="Search by location or report ID..."/></div><button className="filter"><Icon n="filter" s={17}/>Filters <span>âŒ„</span></button></div><div className="table-wrap"><table><thead><tr><th>REPORT</th><th>LOCATION</th><th>REPORTED</th><th>SEVERITY</th><th>STATUS</th><th/></tr></thead><tbody>{list.map(r=><tr key={r.id} onClick={()=>open(r)}><td><div className="report-cell"><div className="thumb" style={{backgroundImage:`url(${r.image})`}}/><div><b>{r.id}</b><small>AI detected</small></div></div></td><td><b>{r.location}</b><small>{r.area}</small></td><td><b>{r.time}</b><small>{r.date}</small></td><td><Badge v={r.severity}/></td><td><Badge v={r.status}/></td><td><button className="row-more"><Icon n="more"/></button></td></tr>)}</tbody></table></div></section></main>}
function Detail({r,back}:{r:Report;back:()=>void}){return <main className="content detail"><header className="detail-top"><button className="back" onClick={back}><Icon n="arrow"/>Back to reports</button><div className="header-actions"><button className="icon-btn notification"><Icon n="bell"/><i/></button><div className="avatar">AK</div></div></header><div className="detail-heading"><div><p className="eyebrow">REPORT DETAILS</p><h1>{r.id} <Badge v={r.status}/></h1><p>Detected by AI and awaiting resolution.</p></div><button className="assign"><Icon n="user" s={18}/>Assign team</button></div><div className="detail-grid"><section><div className="evidence" style={{backgroundImage:`url(${r.image})`}}><span className="evidence-tag">AI confidence 96%</span><button>â†— View full image</button></div><div className="info-card"><h2>Detection details</h2><div className="info-grid"><div><span>Report ID</span><b>{r.id}</b></div><div><span>Severity</span><Badge v={r.severity}/></div><div><span>Reported at</span><b>{r.date}</b></div><div><span>Source</span><b>{r.reporter}</b></div></div><p className="description">{r.description}</p></div></section><aside className="detail-side"><div className="location-card"><h2>Location</h2><div className="mini-map"><div className="road r1"/><div className="road r3"/><span><Icon n="pin" s={28}/></span></div><b>{r.location}</b><p>{r.coordinates}</p><button className="directions"><Icon n="map" s={17}/>Open directions</button></div><div className="activity"><h2>Activity</h2><div><i/><p><b>Report created</b><small>{r.date}</small></p></div><div><i/><p><b>AI analysis completed</b><small>Confidence score: 96%</small></p></div><div><i className="pending"/><p><b>Awaiting assignment</b><small>Assign a field team to continue</small></p></div></div></aside></div></main>}
function App(){
  const[reports,setReports]=useState<Report[]>([])
  const[opened,setOpened]=useState<Report|null>(null)
  const[loading,setLoading]=useState(true)
  const[error,setError]=useState<string|null>(null)
  useEffect(()=>{
    let active=true
    const load=async()=>{
      try{
        const data=await fetchReports()
        if(!active)return
        setReports(data.map(toReport))
        setError(null)
      }catch(err){
        if(active)setError(err instanceof Error?err.message:'Could not reach the backend.')
      }finally{
        if(active)setLoading(false)
      }
    }
    void load()
    const timer=setInterval(()=>{void load()},10000)
    return()=>{active=false;clearInterval(timer)}
  },[])
  return(
    <div className="app-shell">
      <Sidebar/>
      {loading&&reports.length===0
        ? <div className="state-screen">Loading reports…</div>
        : reports.length===0
          ? <div className="state-screen"><b>No reports yet</b><p>{error??'Record a clip in the Trackora mobile app to see it here.'}</p></div>
          : opened
            ? <Detail r={opened} back={()=>setOpened(null)}/>
            : <Dashboard reports={reports} open={setOpened}/>}
      {error&&reports.length>0&&<div className="error-toast">{error}</div>}
    </div>
  )
}
export default App
