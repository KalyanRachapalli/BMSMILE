import {lazy,Suspense,useState} from 'react'
import {ArrowLeft,ArrowRight,Bike,CalendarDays,CarFront,Clock3,MapPin,Plus,ShieldCheck,SlidersHorizontal,UsersRound} from 'lucide-react'
import {Link,useLocation,useNavigate,useSearchParams} from 'react-router-dom'
import {useQuery} from '@tanstack/react-query'
import {api,useAction,useMember,useNetwork,useProfile,useTrips,useVehicles,type Match,type Network,type Preferences,type Profile,type Ride,type Search} from './api'
import {Avatar,Badge,Button,Check,Empty,Feedback,Field,Heading,LinkRow,Loading,Modal} from './components'
import {clock,dateLabel,direction,inputClock,minutes,mode,money,nextDay} from './utils'
const Map=lazy(()=>import('./Map'))
export const weekdays=['Mon','Tue','Wed','Thu','Fri','Sat','Sun']
const pickOptions=(net:Network,profile:Profile|null|undefined)=>net.stops.filter(s=>s.zone_id===profile?.zone_id&&s.zone_id!==null)
const campusOptions=(net:Network)=>net.stops.filter(s=>s.zone_id===null)
const preferredPoint=(points:Network['stops'],id:number|null|undefined)=>points.find(point=>point.id===id)?.id
function emptySearch(net:Network,profile:Profile|null|undefined,prefs:Preferences|null|undefined,day?:string):Search{
 const stops=pickOptions(net,profile)
 return {day:day||net.today,direction:'inbound',stop_id:preferredPoint(stops,prefs?.preferred_stop_id)??stops[0]?.id??0,
  campus_id:preferredPoint(campusOptions(net),prefs?.preferred_campus_id)??null,
  start:profile?.arrival_start??510,end:profile?.arrival_end??540,vehicle_kind:prefs?.vehicle_kind??null,
  helmets:false,minimum_seats:1,maximum_paise:null,sort:'match',page:0}
}
function DayPicker({value,onChange}:{value:number;onChange:(value:number)=>void}){return <div className="weekday-grid" role="group" aria-label="Weekdays">{weekdays.map((label,i)=><button type="button" key={label} aria-pressed={Boolean(value&(1<<i))} onClick={()=>onChange(value^(1<<i))}>{label}</button>)}</div>}
export {DayPicker}
function SearchForm({net,profile,current,onSearch,onPreview,compact=false}:{net:Network;profile:Profile|null|undefined;current:Search;onSearch:(value:Search)=>void;onPreview?:(id:number,hub:number|null)=>void;compact?:boolean}){
 const [form,setForm]=useState(current)
 const [filters,setFilters]=useState(!compact)
 function set<K extends keyof Search>(key:K,value:Search[K]){setForm(old=>({...old,[key]:value}));if(key==='stop_id')onPreview?.(value as number,form.campus_id);if(key==='campus_id')onPreview?.(form.stop_id,value as number|null)}
 function setDirection(value:string){setForm({...form,direction:value,start:value==='outbound'?profile?.departure_start??960:profile?.arrival_start??510,end:value==='outbound'?profile?.departure_end??990:profile?.arrival_end??540})}
 return <form className="form-stack" onSubmit={e=>{e.preventDefault();onSearch({...form,page:0})}}>
  <div className="segmented" aria-label="Direction">{['inbound','outbound'].map(v=><button type="button" key={v} aria-pressed={form.direction===v} onClick={()=>setDirection(v)}>{direction(v)}</button>)}</div>
  <Field label="Residential stop"><select value={form.stop_id} onChange={e=>set('stop_id',+e.target.value)} required><option value="0" disabled>{pickOptions(net,profile).length?'Choose pickup':'No pickup stop in your zone'}</option>{pickOptions(net,profile).map(s=><option key={s.id} value={s.id}>{s.name}{s.community_added?' (commuter added)':''}</option>)}</select></Field>
  <Field label="Campus point"><select value={form.campus_id??''} onChange={e=>set('campus_id',e.target.value?+e.target.value:null)}><option value="">Any approved campus point</option>{campusOptions(net).map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
  <Field label="Ride date"><input type="date" min={net.today} value={form.day} onChange={e=>set('day',e.target.value)} required/></Field>
  <div className="form-grid"><Field label="Window start"><input type="time" value={inputClock(form.start)} onChange={e=>e.target.value&&set('start',minutes(e.target.value))} required/></Field><Field label="Window end"><input type="time" value={inputClock(form.end)} onChange={e=>e.target.value&&set('end',minutes(e.target.value,true))} required/></Field></div>
  <Field label="Vehicle"><select value={form.vehicle_kind||''} onChange={e=>set('vehicle_kind',e.target.value||null)}><option value="">Any vehicle</option><option value="car">Carpool</option><option value="bike">Bikepool</option></select></Field>
  <Check checked={form.helmets} onChange={e=>set('helmets',e.target.checked)}>I have access to a passenger helmet</Check>
  <button type="button" className="text-link filter-toggle" onClick={()=>setFilters(!filters)} aria-expanded={filters}><SlidersHorizontal size={16}/> Filters and sorting</button>
  {filters&&<><div className="form-grid"><Field label="Available seats"><input type="number" min="1" max="8" value={form.minimum_seats} onChange={e=>set('minimum_seats',+e.target.value)} required/></Field><Field label="Max contribution (₹)"><input type="number" min="0" max="10000" step=".01" value={form.maximum_paise===null?'':form.maximum_paise/100} onChange={e=>set('maximum_paise',e.target.value?Math.round(+e.target.value*100):null)} placeholder="Any"/></Field></div><Field label="Sort by"><select value={form.sort} onChange={e=>set('sort',e.target.value)}><option value="match">Best match</option><option value="earliest">Earliest window</option><option value="cost">Lowest contribution</option><option value="distance">Shortest estimated distance</option></select></Field></>}
  <Button type="submit" disabled={!form.stop_id||form.end-form.start<15}>Search rides <ArrowRight size={18}/></Button>
  {form.end-form.start<15&&<small className="muted">Choose a window of at least 15 minutes.</small>}
 </form>
}
function map(net:Network,stop?:number,hub?:number){return <Suspense fallback={<Loading/>}><Map network={net} stopId={stop} campusId={hub}/></Suspense>}
function Eligibility(){
 const member=useMember().data
 const network=useNetwork().data
 const needsSetup=!member?.commute_configured
 const ridesEnabled=network?.demo?network.demo_codes:network?.real_enabled
 const needsRideAccess=ridesEnabled&&(!member?.campus_verified||(!network?.demo&&!member?.adult))
 if(needsSetup)return <div className="notice"><ShieldCheck size={21}/><div>
  <b>Set up your commute</b>
  <Link className="text-link" to="/onboarding">Continue to commute setup <ArrowRight size={15}/></Link>
 </div></div>
 return <div className="notice"><ShieldCheck size={21}/><div>
  <b>{needsRideAccess?'Complete ride access checks':ridesEnabled?'Rides are unavailable for this account':'Ride booking is disabled on this installation'}</b>
  {needsRideAccess&&<Link className="text-link" to="/account?panel=verification">Open ride access <ArrowRight size={15}/></Link>}
 </div></div>
}
export function Home(){
 const net=useNetwork().data
 const member=useMember().data
 const saved=useProfile().data
 const profile=saved?.profile
 const journeys=useTrips().data
 const navigate=useNavigate()
 const [preview,setPreview]=useState<[number?,number?]>([])
 if(!net||!saved)return <Loading/>
 const upcoming=journeys?.bookings.filter(b=>['confirmed','boarded'].includes(b.state)&&b.day>=net.today).sort((a,b)=>a.day.localeCompare(b.day)||a.trip_start-b.trip_start)[0]
 const pending=journeys?.bookings.filter(b=>['requested','accepted'].includes(b.state)).length||0
 return <section className="wrap commute-page"><Heading eyebrow="YOUR COMMUTE" title={member?.alias?'Hello, '+member.alias:'Plan your campus ride'} description="Find a seat or share your next BMSIT&M journey."/>
 <div className="map-layout"><section className="panel search-panel">
 <div className="panel-head"><span className="icon-box"><MapPin size={22}/></span><div><h2>Plan a ride</h2><p>To or from BMSIT&amp;M</p></div></div>
 <div className="view-switch"><span>Find a ride</span><Link to="/offer"><Plus size={16}/> Offer a ride</Link></div>
 {!member?.eligible?<Eligibility/>:<SearchForm key={profile?.zone_id} net={net} profile={profile} current={emptySearch(net,profile,saved.preferences)} onPreview={(p,h)=>setPreview([p,h??undefined])} compact onSearch={data=>navigate('/find',{state:data})}/>}
 </section><div className="home-map">{map(net,preview[0],preview[1])}</div></div>
 <div className="quick-actions"><LinkRow to={'/find?day='+net.today} title="Today’s rides" detail="Find a seat for today" icon={<Clock3 size={20}/>}/><LinkRow to={'/find?day='+nextDay(net.today)} title="Tomorrow’s commute" detail="Plan ahead" icon={<CalendarDays size={20}/>}/><LinkRow to="/schedule" title="Recurring commutes" detail="Manage your weekly schedule"/></div>
 <section className="panel upcoming"><h2>Your journeys</h2>{upcoming?<LinkRow to="/trips" title={direction(upcoming.direction)+' · '+upcoming.campus_name} detail={dateLabel(upcoming.day)+' · '+clock(upcoming.trip_start)}/>:<p className="muted">Confirmed journeys will appear here.</p>}{pending>0&&<Link className="text-link" to="/trips?tab=requests">{pending} pending {pending===1?'request':'requests'}</Link>}</section>
 </section>
}
function RideCard({ride,open}:{ride:Match;open?:()=>void}){
 return <article className="panel ride-card"><div className="ride-meta"><div className="identity"><Avatar name={ride.alias}/><div><b>{ride.alias}</b><span><ShieldCheck size={14}/> Reviews current</span></div></div><Badge tone="green">{ride.kind==='bike'?<Bike size={15}/>:<CarFront size={15}/>} {mode(ride.kind)}</Badge></div>
 <div className="route-steps"><div><i/><span><b>{ride.direction==='inbound'?ride.pickup:ride.campus}</b><small>{direction(ride.direction)} · {dateLabel(ride.day)}</small></span></div><div><i/><span><b>{ride.direction==='inbound'?ride.campus:ride.pickup}</b><small>Campus window {clock(ride.start)}–{clock(ride.end)}</small></span></div></div>
 <div className="ride-foot"><div><strong>{money(ride.fare)}</strong><small>estimated per passenger</small></div><span className="seats"><UsersRound size={16}/> {ride.available} {ride.available===1?'seat':'seats'}</span>{open&&<Button kind="secondary" onClick={open}>View details <ArrowRight size={16}/></Button>}</div></article>
}
function RideDetail({selected,search,close}:{selected:Match;search:Search;close:()=>void}){
 const [requestToken]=useState(()=>crypto.randomUUID())
 const action=useAction()
 const [confirm,setConfirm]=useState(false)
 const [sent,setSent]=useState(false)
 const detail=useQuery({queryKey:['ride-details',selected.id,search],queryFn:()=>api<Match>('/rides/'+selected.id+'/details','POST',search),enabled:!sent,retry:false})
 const d=detail.data
 return <Modal title={confirm?'Review seat request':'Ride details'} description={dateLabel(selected.day)+' · '+direction(selected.direction)} open onOpenChange={open=>!open&&close()}>
 {sent?<><Feedback message="Seat request sent. The driver will review your request."/><Button asChild><Link to="/trips" onClick={close}>Go to My trips</Link></Button></>:<>{detail.isPending?<Loading/>:detail.error?<Feedback error={detail.error.message}/>:d&&<><RideCard ride={d}/><p className="muted">{d.overlap} shared minutes · approximately {d.distance.toFixed(1)} km. Distance is an estimate. The driver covers unfilled seats. A two-occupant comparison is {money(d.high)}.</p>{d.deadline!==null&&<p>Campus deadline {clock(d.deadline)}. Travel time is unavailable.</p>}<p className="muted">Email sharing happens only after confirmation and mutual consent. You can cancel an unboarded request or booking in My trips.</p><Feedback {...action}/><Button className="full" disabled={action.pending} onClick={async()=>{if(!confirm){setConfirm(true);return}const response=await action.run('/rides/'+d.id+'/request',{stop_id:search.stop_id,start:search.start,end:search.end,vehicle_kind:search.vehicle_kind,helmets:search.helmets,request_token:requestToken});if(response)setSent(true)}}>{confirm?'Send seat request':'Request a seat'} <ArrowRight size={16}/></Button></>}</>}
 </Modal>
}
export function Find(){
 const net=useNetwork().data
 const member=useMember().data
 const pf=useProfile().data
 const location=useLocation()
 const [params]=useSearchParams()
 const [input,setInput]=useState<Search|undefined>(location.state as Search|undefined)
 const [formVersion,resetForm]=useState(0)
 const [selected,setSelected]=useState<Match|null>(null)
 const action=useAction()
 const [showMap,setShowMap]=useState(false)
 const result=useQuery({queryKey:['search',input],queryFn:()=>api<Match[]>('/rides/search','POST',input),enabled:!!input&&!!member?.eligible,retry:false})
 const saved=useQuery({queryKey:['saved-searches'],queryFn:()=>api<{id:number;title:string;criteria:Search}[]>('/saved-searches'),enabled:!!member?.eligible})
 if(!net||!pf)return <Loading/>
 const defaultSearch=emptySearch(net,pf.profile,pf.preferences,params.get('day')||undefined)
 const availableDays=pf.preferences?.weekdays??31
 function interest(e:React.FormEvent<HTMLFormElement>){e.preventDefault();const f=new FormData(e.currentTarget);const source=input||defaultSearch;void action.run('/interest',{direction:source.direction,start:minutes(String(f.get('start'))),end:minutes(String(f.get('end')),true),weekdays:availableDays},'POST','Weekday commute interest recorded.')}
 return <section className="wrap commute-page"><Heading eyebrow="RIDE DISCOVERY" title="Find a ride" description="Choose a campus connection and a time that works for you."/>
 {!member?.eligible?<Eligibility/>:<><div className="discover-layout"><section className="panel search-panel"><h2>Search your commute</h2><SearchForm key={formVersion} net={net} profile={pf.profile} current={input||defaultSearch} onSearch={setInput}/>
 <details className="inset"><summary>Saved searches</summary>{(saved.data||[]).map(entry=><div className="spread" key={entry.id}><Button kind="secondary" onClick={()=>{setInput({...entry.criteria,day:entry.criteria.day<net.today?net.today:entry.criteria.day});resetForm(formVersion+1)}}>{entry.title}</Button><Button kind="quiet" aria-label={'Remove '+entry.title} onClick={()=>action.run('/saved-searches/'+entry.id,undefined,'DELETE')}>Remove</Button></div>)}
 {input&&<form className="inline-form" onSubmit={e=>{e.preventDefault();void action.run('/saved-searches',{...input,title:new FormData(e.currentTarget).get('title')})}}><Field label="Search name"><input name="title" maxLength={40} required/></Field><Button kind="secondary" disabled={action.pending}>Save search</Button></form>}<Feedback error={saved.error?.message||action.error} message={action.message}/></details></section>
 <section className="ride-results"><header><h2>{input?'Compatible rides':'Search results'}</h2><Button kind="secondary" onClick={()=>setShowMap(!showMap)}>{showMap?'Hide map':'Show map'}</Button></header>
 {showMap&&map(net,selected?.stop_id||input?.stop_id,selected?.campus_id||input?.campus_id||undefined)}
 {input&&result.isPending?<Loading/>:result.error?<Feedback error={result.error.message}/>:result.data?.length?result.data.map(ride=><RideCard key={ride.id} ride={ride} open={()=>setSelected(ride)}/>):<Empty title={input?'No compatible rides on this page':'Set your commute details'} icon="pin"><p>{input?'Try another date or a wider campus window. Choose a pickup listed on the ride.':'Select a pickup stop and date to see available campus rides.'}</p></Empty>}
 {input&&(input.page>0||result.data?.length===10)&&<div className="actions">{input.page>0&&<Button kind="secondary" onClick={()=>setInput({...input,page:input.page-1})}>Previous page</Button>}{result.data?.length===10&&<Button kind="secondary" onClick={()=>setInput({...input,page:input.page+1})}>Next page</Button>}</div>}
 <details className="panel interest-panel"><summary>Record commute interest</summary><p className="muted">Help campus planning by recording the weekday window you need.</p><form className="form-stack" onSubmit={interest}><div className="form-grid"><Field label="Interest start"><input type="time" name="start" defaultValue={inputClock((input||defaultSearch).start)} required/></Field><Field label="Interest end"><input type="time" name="end" defaultValue={inputClock((input||defaultSearch).end)} required/></Field></div><Button disabled={action.pending}>Save interest</Button><Feedback {...action}/></form></details>
 </section></div>{selected&&input&&<RideDetail selected={selected} search={input} close={()=>setSelected(null)}/>}</>}
 </section>
}

interface Leg {vehicle_id:number;stop_id:number;stop_ids:number[];campus_id:number;direction:string;start_min:number;end_min:number;deadline:number|null;seats:number;helmets:boolean;detour_km:number}
export function Offer(){
 const net=useNetwork().data
 const saved=useProfile().data
 const vehicles=useVehicles().data
 const member=useMember().data
 const current=(useLocation().state as Ride|null)
 if(!net||!vehicles||!saved)return <Loading/>
 const approved=vehicles.filter(v=>v.active&&v.vehicle_review_until&&v.licence_review_until)
 const stops=pickOptions(net,saved.profile)
 const campus=campusOptions(net)
 return <section className="wrap commute-page"><Heading eyebrow="DRIVER TOOLS" title={current?'Edit a dated ride':'Offer a ride'} description="Share a seat on a journey you already plan to make."/>
 {!member?.eligible?<Eligibility/>:!approved.length||!stops.length||!campus.length?<Empty title="Set up your vehicle and pickup points">{!approved.length&&<p>Ask an administrator to record your vehicle and licence reviews.</p>}{!stops.length&&<p>Add a residential pickup stop in commute setup.</p>}{!campus.length&&<p>An administrator needs to add a campus point.</p>}<div className="actions">{!approved.length&&<Button asChild><Link to="/vehicles">Manage vehicles</Link></Button>}{!stops.length&&<Button kind="secondary" asChild><Link to="/onboarding">Set up pickup stop</Link></Button>}</div></Empty>:<OfferForm key={current?.id??'new'} net={net} stops={stops} hubs={campus} vehicles={approved} current={current} profile={saved.profile} prefs={saved.preferences}/>}</section>
}
function OfferForm({net,stops,hubs,vehicles,current,profile,prefs}:{net:Network;stops:Network['stops'];hubs:Network['stops'];vehicles:NonNullable<ReturnType<typeof useVehicles>['data']>;current:Ride|null;profile:Profile|null;prefs:Preferences|null}){
 const navigate=useNavigate()
 const action=useAction()
 const [step,setStep]=useState(0)
 const [days,setDays]=useState(0)
 const [date,setDate]=useState(current?.day??net.today)
 const [agreedRequests,setAgreedRequests]=useState('')
 const editRequests=useQuery({
  queryKey:['edit-requests',current?.id],enabled:!!current,
  queryFn:()=>api<{id:number;alias:string}[]>('/rides/'+current?.id+'/edit-requests'),
 })
 const pending=editRequests.data??[]
 const pendingKey=pending.map(request=>request.id).join(',')
 const [pricing,setPricing]=useState<{distance:number;contribution:number}|null>(null)
 const [leg,setLeg]=useState<Leg>(current?{vehicle_id:current.vehicle_id,stop_id:current.stop_id,stop_ids:current.stop_ids?.length?current.stop_ids:[current.stop_id],campus_id:current.campus_id,direction:current.direction,start_min:current.start_min,end_min:current.end_min,deadline:current.deadline,seats:current.seats,helmets:!!current.helmets,detour_km:current.detour_km}:{vehicle_id:vehicles[0].id,stop_id:preferredPoint(stops,prefs?.preferred_stop_id)??stops[0].id,stop_ids:[preferredPoint(stops,prefs?.preferred_stop_id)??stops[0].id],campus_id:preferredPoint(hubs,prefs?.preferred_campus_id)??hubs[0].id,direction:'inbound',start_min:profile?.arrival_start??510,end_min:profile?.arrival_end??540,deadline:null,seats:Math.min(vehicles[0].passenger_capacity,profile?.seats_offered||1),helmets:false,detour_km:prefs?.preferred_detour_km??0})
 const routeOptions=net.stops.filter(point=>point.zone_id!==null&&(
  point.zone_id===profile?.zone_id||net.corridors.some(corridor=>
   corridor.zone_ids.includes(profile?.zone_id||'')&&corridor.zone_ids.includes(point.zone_id!)
  )
 ))
 const routeNames=leg.stop_ids.map(id=>routeOptions.find(point=>point.id===id)?.name)
 const hubName=hubs.find(point=>point.id===leg.campus_id)?.name
 const itinerary=leg.direction==='inbound'?[...routeNames,hubName]:[hubName,...routeNames]
 const vehicle=vehicles.find(v=>v.id===leg.vehicle_id)
 const set=<K extends keyof Leg,>(key:K,value:Leg[K])=>setLeg(old=>({...old,[key]:value}))
 function setPickups(ids:number[]){
  setLeg(previous=>({...previous,stop_ids:ids,stop_id:ids[0]}))
 }
 function changeDirection(value:string){
  setLeg(previous=>{
   const ids=[...previous.stop_ids].reverse()
   return {...previous,direction:value,deadline:null,stop_ids:ids,stop_id:ids[0]}
  })
 }
 async function next(e:React.FormEvent){
  e.preventDefault()
  if(step===0){setStep(1);return}
  if(step===1){const value=await action.run<{distance:number;contribution:number}>('/rides/quote',leg,'POST','');if(value){setPricing(value);setStep(2)}return}
  const response=await action.run(current?'/rides/'+current.id:'/rides',current?{...leg,cancel_request_ids:pending.map(request=>request.id)}:{...leg,day:date,weekdays:days},current?'PUT':'POST')
  if(response)navigate('/trips')
  else if(current){setAgreedRequests('');void editRequests.refetch()}
 }
 return <div className="map-layout offer-layout"><div className="panel search-panel"><ol className="progress">{['Route & time','Vehicle & seats','Review'].map((name,i)=><li key={name} aria-current={i===step?'step':undefined}><b>{i+1}</b>{name}</li>)}</ol><form className="form-stack" onSubmit={next}>
 {step===0&&<><Field label="Direction"><select value={leg.direction} onChange={e=>changeDirection(e.target.value)}><option value="inbound">To campus</option><option value="outbound">From campus</option></select></Field>
 <p className="muted">List up to four residential stops in travel order. The stop at your home end must be in your saved zone.</p>
 {leg.stop_ids.map((id,index)=>{
  const atHome=index===(leg.direction==='inbound'?0:leg.stop_ids.length-1)
  const choices=(atHome?stops:routeOptions).filter(point=>point.id===id||!leg.stop_ids.includes(point.id))
  return <div className="inline-form" key={index}>
   <Field label={index===0?'Residential stop':`Residential stop ${index+1}`}>
    <select value={id||''} required onChange={e=>setPickups(leg.stop_ids.map((stop,i)=>i===index?+e.target.value:stop))}>
     <option value="">Choose a residential stop</option>
     {choices.map(point=><option key={point.id} value={point.id}>{point.name}{point.community_added?' (commuter added)':''}</option>)}
    </select>
   </Field>
   {!atHome&&<Button type="button" kind="quiet" onClick={()=>setPickups(leg.stop_ids.filter((_,i)=>i!==index))}>Remove stop</Button>}
  </div>
 })}
 {leg.stop_ids.length<4&&<div><Button type="button" kind="secondary" onClick={()=>setPickups(leg.direction==='inbound'?[...leg.stop_ids,0]:[0,...leg.stop_ids])}>Add another stop</Button></div>}

 <Field label="Campus point"><select value={leg.campus_id} onChange={e=>set('campus_id',+e.target.value)}>{hubs.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
 <Field label="Ride date"><input type="date" min={net.today} value={date} onChange={e=>setDate(e.target.value)} disabled={!!current} required/></Field>
 <div className="form-grid"><Field label="Window start"><input type="time" value={inputClock(leg.start_min)} onChange={e=>e.target.value&&set('start_min',minutes(e.target.value))} required/></Field><Field label="Window end"><input type="time" value={inputClock(leg.end_min)} onChange={e=>e.target.value&&set('end_min',minutes(e.target.value,true))} required/></Field></div>
 {leg.direction==='inbound'&&<Field label="Campus arrival deadline (optional)"><input type="time" value={leg.deadline===null?'':inputClock(leg.deadline)} onChange={e=>set('deadline',e.target.value?minutes(e.target.value,true):null)}/></Field>}
 {!current&&<><span className="field-title">Repeat on these weekdays (optional)</span><DayPicker value={days} onChange={setDays}/></>}</>}
 {step===1&&<><Field label="Reviewed vehicle"><select value={leg.vehicle_id} onChange={e=>setLeg({...leg,vehicle_id:+e.target.value,seats:1,helmets:false})}>{vehicles.map(v=><option key={v.id} value={v.id}>{v.model} · {mode(v.kind)}</option>)}</select></Field>
 <Field label="Passenger seats"><input type="number" min={1} max={vehicle?.passenger_capacity||1} value={leg.seats} onChange={e=>set('seats',+e.target.value)} required/></Field>{vehicle?.kind==='bike'&&<Check required checked={leg.helmets} onChange={e=>set('helmets',e.target.checked)}>Both people will have a helmet</Check>}
 <Field label="Detour tolerance (km)" help="Saved with the offer. Current discovery matches riders at the same stop."><input type="number" min={0} max={30} step="any" value={leg.detour_km} onChange={e=>set('detour_km',+e.target.value)} required/></Field></>}
 {step===2&&<div className="review"><Badge>{days?'Recurring ride':'One-time ride'}</Badge><h3>{itinerary.join(' → ')}</h3><p>{direction(leg.direction)} · {dateLabel(date)} · {clock(leg.start_min)}–{clock(leg.end_min)}</p><p>{vehicle?.model} · {leg.seats} passenger {leg.seats===1?'seat':'seats'}</p>{pricing&&<p><strong>{money(pricing.contribution)}</strong> estimate per passenger · approx. {pricing.distance.toFixed(1)} km</p>}<p className="muted">The driver covers empty seats. Route distances are illustrative estimates.</p></div>}
 {step===2&&current&&pending.length>0&&<div className="notice form-stack">
  <b>Saving a change cancels these pending requests</b>
  <ul>{pending.map(request=><li key={request.id}>{request.alias} (request #{request.id})</li>)}</ul>
  <Check checked={agreedRequests===pendingKey} onChange={e=>setAgreedRequests(e.target.checked?pendingKey:'')}>Cancel these requests and notify the riders</Check>
 </div>}
 {step===2&&current&&editRequests.isError&&<Feedback error={editRequests.error.message}/>}
 <Feedback {...action}/><div className="actions">{step>0&&<Button kind="secondary" type="button" onClick={()=>setStep(step-1)}><ArrowLeft size={16}/> Back</Button>}<Button type="submit" disabled={action.pending||leg.end_min-leg.start_min<15||Boolean(current&&step===2&&(!editRequests.isSuccess||pending.length&&agreedRequests!==pendingKey))}>{step<2?'Continue':current?'Save ride changes':'Publish ride'} <ArrowRight size={16}/></Button></div></form></div><div className="desktop-map">{map(net,leg.stop_id,leg.campus_id)}</div></div>
}

