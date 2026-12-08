import {lazy,Suspense,useState} from 'react'
import {useQuery} from '@tanstack/react-query'
import {Bar,BarChart,CartesianGrid,ResponsiveContainer,Tooltip,XAxis,YAxis} from 'recharts'
import {CalendarDays,ChartNoAxesCombined,Database,Leaf,MapPin,ShieldCheck,Truck,UsersRound} from 'lucide-react'
import {Link} from 'react-router-dom'
import {api,useAction,useMember,useNetwork,useProfile,type Network,type Point} from './api'
import {Badge,Button,Check,Empty,Feedback,Field,Heading,Loading} from './components'
import {clock,dateLabel,direction,money,words} from './utils'
const Map=lazy(()=>import('./Map'))
type Cell=string|number
function DataTable({headers,rows}:{headers:string[];rows:Cell[][]}){
 const [search,setSearch]=useState('')
 const [sort,setSort]=useState<[number,boolean]|null>(null)
 const [page,setPage]=useState(0)
 const filtered=rows.filter(row=>row.some(cell=>String(cell).toLowerCase().includes(search.toLowerCase())))
 if(sort)filtered.sort((a,b)=>{const [i,asc]=sort;const l=a[i],r=b[i];return (typeof l==='number'&&typeof r==='number'?l-r:String(l).localeCompare(String(r)))*(asc?1:-1)})
 const current=Math.min(page,Math.max(0,Math.ceil(filtered.length/10)-1))
 return <><input className="table-search" type="search" value={search} onChange={e=>{setSearch(e.target.value);setPage(0)}} aria-label="Filter table" placeholder="Filter rows…"/>
 <div className="table-scroll"><table><thead><tr>{headers.map((name,i)=><th key={name} aria-sort={sort?.[0]===i?sort[1]?'ascending':'descending':'none'}><button onClick={()=>setSort([i,sort?.[0]===i?!sort[1]:true])}>{name}</button></th>)}</tr></thead><tbody>{filtered.slice(current*10,current*10+10).map((row,i)=><tr key={i}>{row.map((cell,j)=><td key={j}>{cell}</td>)}</tr>)}</tbody></table></div>
 {!filtered.length&&<p className="muted">No visible rows.</p>}{filtered.length>10&&<div className="actions"><Button kind="quiet" disabled={current===0} onClick={()=>setPage(current-1)}>Previous</Button><span>Page {current+1}</span><Button kind="quiet" disabled={(current+1)*10>=filtered.length} onClick={()=>setPage(current+1)}>Next</Button></div>}</>
}
function Chart({data,color='#315d85'}:{data:{label:string;value:number}[];color?:string}){
 if(!data.length)return <p className="muted">There are no visible values for this chart.</p>
 return <div className="chart" aria-label="Bar chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={data}><CartesianGrid stroke="#e3ebf1" vertical={false}/><XAxis dataKey="label" fontSize={12}/><YAxis allowDecimals={false} fontSize={12}/><Tooltip/><Bar dataKey="value" name="Count" fill={color} radius={[6,6,0,0]}/></BarChart></ResponsiveContainer></div>
}
interface Measure {fuel_saved_litres:number;savings_inr:number;co2_saved_kg:number;tree_years:number}
interface Estimate {low:Measure;high:Measure;distance:number;fuel:string;mileage:number;fuel_price:number;working_days:number;daily_trips:number;emission_factor:number;detour:number}
function Metric({label,value,unit}:{label:string;value:string|number;unit?:string}){return <div className="metric"><span>{label}</span><strong>{value}<small> {unit}</small></strong></div>}
export function Impact(){
 const profile=useProfile().data
 const action=useAction()
 const [mode,setMode]=useState('carpool')
 const [occupants,setOccupants]=useState(2)
 const [report,setReport]=useState(false)
 const [estimate,setEstimate]=useState<Estimate|null>(null)
 const data=useQuery({queryKey:['impact'],queryFn:()=>api<{month:string;completed:Record<string,number>;saved:Measure&{adopted_mode:string}|null}>('/impact')})
 return <section className="wrap commute-page"><Heading eyebrow="MORE SUSTAINABLE COMMUTES" title="My impact" description="See completed journeys and model your monthly savings."/>
 {!profile?.profile?<Empty title="Set your commute profile first"><Button asChild><Link to="/account">Open profile</Link></Button></Empty>:<div className="two-panels"><section className="panel"><h2>Completed shared journeys</h2><Metric label="This campus month" value={data.data?.completed[data.data.month]??0}/><Chart data={Object.entries(data.data?.completed||{}).map(([label,value])=>({label,value}))} color="#27806a"/><p className="muted">Recorded after both participants confirm arrival.</p></section>
 <section className="panel form-stack"><h2>Estimate monthly savings</h2><form className="form-stack" onSubmit={async e=>{e.preventDefault();const x=await action.run<Estimate>('/impact/estimate',{mode,occupants},'POST','');setEstimate(x||null)}}>
 <Field label="Compare solo driving with"><select value={mode} onChange={e=>{setMode(e.target.value);setEstimate(null);setReport(false)}}>{[['carpool','Carpool'],['bus','Bus'],['metro','Metro feeder'],['walk','Walking'],['cycle','Cycling']].map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></Field>{mode==='carpool'&&<Field label="Occupants including driver"><input type="number" min="2" max="9" value={occupants} onChange={e=>{setOccupants(+e.target.value);setEstimate(null)}} required/></Field>}<Button disabled={action.pending}><Leaf size={17}/> Calculate estimate</Button></form>
 {estimate&&<><div className="metric-grid"><Metric label="Fuel saved" value={estimate.high.fuel_saved_litres.toFixed(1)} unit="L"/><Metric label="Fuel cost saved" value={money(estimate.high.savings_inr*100)}/><Metric label="Tailpipe CO₂ avoided" value={estimate.high.co2_saved_kg.toFixed(1)} unit="kg"/><Metric label="Tree-years equivalent" value={estimate.high.tree_years.toFixed(3)}/></div>
 <p>{mode==='carpool'?'With detour: '+estimate.low.fuel_saved_litres.toFixed(1)+'–'+estimate.high.fuel_saved_litres.toFixed(1)+' L · '+money(estimate.low.savings_inr*100)+'–'+money(estimate.high.savings_inr*100)+' · '+estimate.low.co2_saved_kg.toFixed(1)+'–'+estimate.high.co2_saved_kg.toFixed(1)+' kg CO₂.':'The model assumes the selected mode avoids private vehicle fuel.'}</p>
 <details><summary>Assumptions</summary><p>{estimate.distance.toFixed(1)} km one-way · {estimate.mileage} km/L · {estimate.fuel} at {money(estimate.fuel_price*100)}/L · {estimate.working_days} working days × {estimate.daily_trips} trips/day · {estimate.emission_factor} kg CO₂/L · {Math.round(estimate.detour*100)}% detour scenario.</p><p>The headline and saved figures use the no-detour estimate. The model excludes transit operations and fares.</p></details>
 <Check checked={report} onChange={e=>setReport(e.target.checked)}>I used this mode for commuting this month.</Check><Button kind="secondary" disabled={!report||action.pending} onClick={()=>action.run('/impact/report',{mode,occupants,reported:report})}>Save monthly impact</Button></>}
 {data.data?.saved&&<div className="inset"><b>Saved for {data.data.month}</b><p>{data.data.saved.adopted_mode} · {data.data.saved.fuel_saved_litres.toFixed(1)} L · {money(data.data.saved.savings_inr*100)} · {data.data.saved.co2_saved_kg.toFixed(1)} kg CO₂</p><Button kind="quiet" disabled={action.pending} onClick={()=>action.run('/impact/report',undefined,'DELETE')}>Remove monthly report</Button></div>}
 <Feedback error={action.error||data.error?.message} message={action.message}/></section></div>}</section>
}
interface Demand {zone_counts:Record<string,number>;corridor_counts:Record<string,number>;arrival_counts:Record<string,number>;shuttles:{corridor_id:string;window_start:number;commuters:number}[];impact:{fuel_saved_litres:number|null;savings_inr:number|null;co2_saved_kg:number|null};month:string;window_minutes:number;k:number;shuttle_threshold:number;interest:{zone:string;direction:string;start:number;count:number}[];open_offers:number|null}
function DemandView({net,tab}:{net:Network;tab:string}){
 const data=useQuery({queryKey:['demand'],queryFn:()=>api<Demand>('/admin/demand')})
 if(data.isPending)return <Loading/>
 if(!data.data)return <Feedback error={data.error?.message}/>
 const d=data.data
 const label=(start:number)=>clock(start)+'–'+clock(Math.min(1440,start+d.window_minutes))
 const corridor=(id:string)=>net.corridors.find(c=>c.id===id)?.name||id
 return <><div className="notice"><ShieldCheck size={19}/><p>Groups below {d.k} are suppressed before aggregation. Published demand counts are rounded. Shuttle eligibility uses the internal count.</p></div>
 {tab==='demand'&&<><div className="two-panels"><section className="panel"><h2>Commuters by zone</h2><DataTable headers={['Residential zone','Approx. commuters']} rows={Object.entries(d.zone_counts).map(([z,n])=>[net.zones.find(a=>a.id===z)?.name||z,n])}/></section><section className="panel"><h2>Commuters by corridor</h2><DataTable headers={['Corridor','Approx. commuters']} rows={Object.entries(d.corridor_counts).map(([z,n])=>[corridor(z),n])}/><p className="muted">A zone can be counted in more than one corridor.</p></section></div><section className="panel"><h2>Arrival windows</h2><Chart data={Object.entries(d.arrival_counts).map(([key,value])=>({label:label(+key),value}))}/></section></>}
 {tab==='map'&&<section><Suspense fallback={<Loading/>}><Map network={net} counts={d.zone_counts}/></Suspense><p className="muted">Marker sizes use only the rounded demand figures. Locations and routes are illustrative.</p></section>}
 {tab==='shuttle'&&<section className="panel"><h2>Shuttle planning</h2><p>Eligible corridors have more than {d.shuttle_threshold} commuters in one visible arrival window before rounding.</p><DataTable headers={['Corridor','Arrival window','Approx. commuters']} rows={d.shuttles.map(s=>[corridor(s.corridor_id),label(s.window_start),s.commuters])}/></section>}
 {tab==='activity'&&<section className="panel"><h2>Ride activity</h2><Metric label="Approximate open dated offers" value={d.open_offers??'—'}/><h3>Commute interest</h3><DataTable headers={['Zone','Direction','Window','Approx. commuters']} rows={d.interest.map(r=>[r.zone,direction(r.direction),label(r.start),r.count])}/></section>}
 {tab==='impact'&&<section className="panel"><h2>Monthly impact · {d.month}</h2><p>Mode-use estimates from visible groups. Unavailable amounts are shown as a dash.</p><div className="metric-grid"><Metric label="Fuel saved" value={d.impact.fuel_saved_litres?.toFixed(1)??'—'} unit="L"/><Metric label="Fuel cost saved" value={d.impact.savings_inr===null?'—':money(d.impact.savings_inr*100)}/><Metric label="CO₂ avoided" value={d.impact.co2_saved_kg?.toFixed(1)??'—'} unit="kg"/></div></section>}
 </>}
function Operations({net,tab}:{net:Network;tab:string}){
 const member=useMember().data
 const action=useAction()
 const [csv,setCsv]=useState('')
 const [preview,setPreview]=useState<{count:number;categories:Record<string,number>}|null>(null)
 const [mergeFrom,setMergeFrom]=useState('')
 const [mergeInto,setMergeInto]=useState('')
 const fetchable=tab!=='roster'&&(tab!=='reports'||!!member?.moderator)
 const data=useQuery({queryKey:['ops',tab],queryFn:()=>api<unknown[]>('/admin/'+tab),enabled:fetchable,retry:false})
 const minDate=net.today
 if(data.isPending&&fetchable)return <Loading/>
 return <section className="panel form-stack">
 {tab==='roster'&&<><h2>Campus roster</h2><p>Provide an institution-approved CSV with columns <code>identity_id,email,category,active</code>. Active values are 0 or 1.</p><Field label="Upload approved roster"><input accept=".csv,text/csv" type="file" onChange={async e=>{setPreview(null);const f=e.target.files?.[0];setCsv(f&&f.size<=512000?await f.text():'')}}/></Field><Button kind="secondary" disabled={!csv||action.pending} onClick={async()=>setPreview((await action.run<{count:number;categories:Record<string,number>}>('/admin/roster/preview',{content:csv},'POST',''))??null)}>Preview roster</Button>{preview&&<><DataTable headers={['Category','Valid entries']} rows={Object.entries(preview.categories)}/><Button disabled={action.pending} onClick={()=>action.run('/admin/roster',{content:csv},'POST','Roster imported.')}>Import {preview.count} records</Button></>}</>}
 {tab==='stops'&&<><h2>Pickup and campus points</h2>{(data.data as Point[]||[]).map(p=><div className="spread" key={p.id}><span><strong>{p.name}</strong> · {p.zone_name||'Campus'}{p.community_added?' · Commuter added':''}</span><Button kind="secondary" disabled={action.pending} onClick={()=>action.run('/admin/stops/'+p.id,{active:!p.active},'PUT')}>{p.active?'Deactivate':'Activate'}</Button></div>)}
 <div className="inset"><h3>Merge duplicate stops</h3><p>Choose source and destination stops in the same residential zone or campus-point type. Ride, schedule, booking and saved-search references move to the destination. The source is deactivated and the merge is recorded.</p><form className="form-grid" onSubmit={e=>{e.preventDefault();void action.run('/admin/stops/merge',{source_id:+mergeFrom,target_id:+mergeInto},'POST','Stops merged.')}}><Field label="Duplicate to retire"><select required value={mergeFrom} onChange={e=>setMergeFrom(e.target.value)}><option value="">Choose source</option>{(data.data as Point[]||[]).map(p=><option key={p.id} value={p.id}>{p.name} · {p.zone_name||'Campus'}</option>)}</select></Field><Field label="Canonical stop to keep"><select required value={mergeInto} onChange={e=>setMergeInto(e.target.value)}><option value="">Choose target</option>{(data.data as Point[]||[]).filter(p=>p.active).map(p=><option key={p.id} value={p.id}>{p.name} · {p.zone_name||'Campus'}</option>)}</select></Field><Button disabled={action.pending||!mergeFrom||!mergeInto||mergeFrom===mergeInto}>Merge stops</Button></form></div>
 <form className="form-stack" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);const num=(k:string)=>f.get(k)?+String(f.get(k)):null;void action.run('/admin/stops',{name:f.get('name'),zone_id:f.get('zone')||null,lat:num('lat'),lon:num('lon')})}}><Field label="Approved point name"><input name="name" maxLength={80} required/></Field><Field label="Type or residential zone"><select name="zone"><option value="">Campus point</option>{net.zones.map(z=><option value={z.id} key={z.id}>{z.name}</option>)}</select></Field><div className="form-grid"><Field label="Approved latitude (optional)"><input name="lat" type="number" step="any" min="-90" max="90"/></Field><Field label="Approved longitude (optional)"><input name="lon" type="number" step="any" min="-180" max="180"/></Field></div><Button disabled={action.pending}>Add approved point</Button></form></>}
 {tab==='calendar'&&<><h2>Academic calendar</h2><DataTable headers={['Date','Entry','Category']} rows={(data.data as {day:string;label:string;kind:string}[]||[]).map(r=>[dateLabel(r.day),r.label,r.kind])}/><form className="form-stack" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);void action.run('/admin/calendar',{day:f.get('day'),label:f.get('label'),kind:f.get('kind')},'PUT')}}><Field label="Date"><input type="date" name="day" min={minDate} required/></Field><Field label="Approved event name"><input name="label" maxLength={100} required/></Field><Field label="Category"><select name="kind">{['holiday','exam','event','special','placement'].map(c=><option key={c}>{c}</option>)}</select></Field><Button disabled={action.pending}>Save calendar entry</Button></form></>}
 {tab==='pilots'&&<><h2>Corridor pilots</h2><p>Planning designations do not restrict ride discovery.</p>{(data.data as {id:string;name:string;active:number}[]||[]).map(p=><div className="spread" key={p.id}><strong>{p.name} <Badge>{p.active?'Active pilot':'No pilot'}</Badge></strong><Button kind="secondary" disabled={action.pending} onClick={()=>action.run('/admin/pilots/'+p.id,{active:!p.active},'PUT')}>{p.active?'End pilot':'Activate pilot'}</Button></div>)}</>}
 {tab==='reports'&&<><h2>Restricted reports</h2>{!member?.moderator?<p>A separate moderation grant is required.</p>:!(data.data as unknown[]||[]).length?<p>No reports have been submitted.</p>:(data.data as {id:number;category:string;description:string;state:string}[]).map(r=>{const valid:Record<string,string[]>={submitted:['under_review','referred','closed'],under_review:['resolved','referred','closed'],referred:['under_review','resolved','closed']};return <details className="inset" key={r.id}><summary>{r.category} · {words(r.state)}</summary><p>{r.description}</p>{valid[r.state]&&<form className="form-stack" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);void action.run('/admin/reports/'+r.id,{state:f.get('state'),outcome:f.get('outcome'),restrict_days:+String(f.get('days'))},'PUT')}}><Field label="Review status"><select name="state">{valid[r.state].map(s=><option key={s} value={s}>{words(s)}</option>)}</select></Field><Field label="Reviewed outcome"><textarea name="outcome" maxLength={500} required/></Field><Field label="Restriction days (resolved only)"><input name="days" type="number" min="0" max="30" defaultValue={0}/></Field><Button disabled={action.pending}>Save restricted review</Button></form>}</details>})}</>}
 <Feedback error={data.error?.message||action.error} message={action.message}/>
 </section>
}
const tabs=[['demand','Demand analytics',ChartNoAxesCombined],['map','Demand map',MapPin],['shuttle','Shuttle planning',Truck],['activity','Ride activity',CalendarDays],['impact','Impact analytics',Leaf],['roster','Campus roster',UsersRound],['stops','Approved points',MapPin],['calendar','Academic calendar',CalendarDays],['pilots','Corridor pilots',Database],['reports','Restricted reports',ShieldCheck]] as const
export function AdminPage(){
 const net=useNetwork().data
 const [tab,setTab]=useState<string>('demand')
 if(!net)return <Loading/>
 return <section className="wrap commute-page"><Heading eyebrow="CAMPUS OPERATIONS" title="Transport dashboard" description="Planning and operations for the campus mobility programme."/><div className="admin-layout"><nav className="panel admin-nav" aria-label="Transport dashboard sections">{tabs.map(([key,label,Icon])=><button key={key} aria-pressed={tab===key} onClick={()=>setTab(key)}><Icon size={18}/>{label}</button>)}</nav><div className="admin-view"><h2 className="section-title">{tabs.find(t=>t[0]===tab)?.[1]}</h2>{['demand','map','shuttle','activity','impact'].includes(tab)?<DemandView key={tab} net={net} tab={tab}/>:<Operations key={tab} net={net} tab={tab}/>}</div></div></section>
}

