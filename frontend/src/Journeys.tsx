import {useEffect,useState} from 'react'
import {useQuery} from '@tanstack/react-query'
import {ArrowRight,Bell,CalendarDays,Flag,ShieldCheck,Ticket} from 'lucide-react'
import {Link,useSearchParams} from 'react-router-dom'
import {api,useAction,useMember,useNetwork,useTrips,type Booking,type Ride} from './api'
import {Avatar,Badge,Button,Check,Empty,Feedback,Field,Heading,Loading,Modal} from './components'
import {bookingTab,clock,dateLabel,direction,minutes,money,words} from './utils'

const categories=['Unsafe driving','Harassment','No-show','Vehicle mismatch','Fake profile','Payment dispute','Other concern']
const stages=['requested','accepted','confirmed','boarded','completed']
const isOpen=(state:string)=>['requested','accepted','confirmed'].includes(state)
const bookingLabel=(state:string)=>state==='expired_unresolved'?'Expired without boarding':state==='completed_unverified'?'Completion unverified':words(state)
function Groups({ride}:{ride:Ride}){
 const [open,setOpen]=useState(false)
 const groups=useQuery({queryKey:['groups',ride.id],queryFn:()=>api<{aliases:string[];overlap:number}[]>('/rides/'+ride.id+'/groups'),enabled:open})
 return <><Button kind="quiet" onClick={()=>setOpen(!open)}>{open?'Hide compatible group options':'View compatible group options'}</Button>{open&&(groups.isPending?<Loading/>:groups.error?<Feedback error={groups.error.message}/>:groups.data?.length?<ul>{groups.data.map((g,i)=><li key={i}>{g.aliases.join(', ')} · {g.overlap} shared minutes</li>)}</ul>:<p className="muted">No compatible group requests yet.</p>)}</>
}
function Offered({ride}:{ride:Ride}){
 const action=useAction()
 const [confirm,setConfirm]=useState(false)
 return <article className="panel trip-card"><div className="ride-meta"><div><h3>{ride.stop_name} ↔ {ride.campus_name}</h3><p>{dateLabel(ride.day)} · {direction(ride.direction)} · {clock(ride.start_min)}–{clock(ride.end_min)}</p></div><Badge>{ride.status}</Badge></div>
 <p>{ride.model} · {ride.seats} passenger seats</p>{Boolean(ride.reconfirm)&&<div className="notice">A calendar change requires reconfirmation. <Button kind="secondary" disabled={action.pending} onClick={()=>action.run('/rides/'+ride.id+'/reconfirm')}>Reconfirm</Button></div>}
 {ride.status==='open'&&<><Groups ride={ride}/>{ride.has_boarded?<p className="notice">A passenger has boarded. You can cancel an individual unboarded seat from its booking in My trips.</p>:<div className="actions"><Button kind="secondary" asChild><Link to="/offer" state={ride}>Edit ride</Link></Button><Button kind="quiet" onClick={()=>setConfirm(true)}>Cancel ride</Button></div>}</>}
 <Feedback {...action}/>{confirm&&<Modal title="Cancel this ride?" description="Affected riders will be notified in the app." open onOpenChange={setConfirm}><form className="form-stack" onSubmit={async e=>{e.preventDefault();const f=new FormData(e.currentTarget);if(await action.run('/rides/'+ride.id+'/cancel',{reason:f.get('reason')}))setConfirm(false)}}><Field label="Reason (optional)"><input name="reason" maxLength={180}/></Field><Feedback {...action}/><Button kind="danger" disabled={action.pending}>Cancel ride</Button></form></Modal>}</article>
}
function Contact({id,legacy=false}:{id:number;legacy?:boolean}){
 const query=useQuery({queryKey:['contact',legacy,id],queryFn:()=>api<{email:string|null}>((legacy?'/requests/':'/bookings/')+id+'/contact'),staleTime:0,refetchInterval:4000,gcTime:0,retry:false})
 return <>{query.isFetching||query.isError?null:query.data?.email?<p className="contact-line">{query.data.email}</p>:<p className="muted">Email is hidden until both people consent.</p>}</>
}
function SharedPhone({id}:{id:number}){
 const query=useQuery({queryKey:['shared-phone',id],queryFn:()=>api<{phone:string|null}>('/bookings/'+id+'/phone'),retry:false})
 return query.isPending?<Loading/>:query.error?<Feedback error={query.error.message}/>:query.data?.phone?<p className="contact-line"><a href={'tel:'+query.data.phone}>{query.data.phone}</a></p>:<p className="muted">Phone is hidden until both participants consent.</p>
}
function Settlement({id,driver}:{id:number;driver:boolean}){
 const action=useAction()
 const x=useQuery({queryKey:['settlement',id],queryFn:()=>api<{method:string;state:string}|null>('/bookings/'+id+'/settlement')})
 const path='/bookings/'+id+'/settlement'
 return <div className="inset"><h4>Manual contribution record</h4>{x.data?<p>{words(x.data.state)} · {x.data.method}</p>:<p className="muted">No contribution has been recorded.</p>}
 {!x.data&&!driver&&<form className="inline-form" onSubmit={e=>{e.preventDefault();void action.run(path,{action:'payer_marked',method:new FormData(e.currentTarget).get('method')})}}><Field label="Method"><select name="method"><option value="cash">Cash</option><option value="upi">UPI outside BMSMiles</option></select></Field><Button disabled={action.pending}>Record as paid</Button></form>}
 {x.data?.state==='payer_marked'&&<div className="actions">{driver&&<Button disabled={action.pending} onClick={()=>action.run(path,{action:'receipt_confirmed'})}>Confirm receipt</Button>}<Button kind="secondary" disabled={action.pending} onClick={()=>action.run(path,{action:'disputed'})}>Dispute</Button></div>}<Feedback {...action}/></div>
}
function Conversation({id}:{id:number}){
 const action=useAction()
 const path='/bookings/'+id+'/messages'
 const query=useQuery({queryKey:['messages',id],queryFn:()=>api<{id:number;message:string;mine:boolean;sent_at:number}[]>(path),refetchInterval:8000,gcTime:0,retry:false})
 return <div className="inset"><h4>Pickup updates</h4>{query.error?<Feedback error={query.error.message}/>:<>{query.data?.length?query.data.map(row=><p key={row.id}><b>{row.mine?'You':'Commute partner'}</b> · {row.message} <small>{new Date(row.sent_at*1000).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit'})}</small></p>):<p className="muted">No pickup updates yet.</p>}<form className="inline-form" onSubmit={e=>{e.preventDefault();void action.run(path,{phrase:new FormData(e.currentTarget).get('phrase')},'POST','Update sent.')}}><Field label="Quick update"><select name="phrase"><option value="at_pickup">I’m at the pickup point.</option><option value="on_the_way">I’m on my way.</option><option value="running_late">I’m running late.</option></select></Field><Button disabled={query.isPending||action.pending}>Send update</Button></form><Feedback {...action}/></>}</div>
}
function BookingCard({booking:b}:{booking:Booking}){
 const net=useNetwork().data
 const action=useAction()
 const [detail,setDetail]=useState(false)
 const [confirm,setConfirm]=useState(false)
 const [showContact,setShowContact]=useState(false)
 const [showPhone,setShowPhone]=useState(false)
 const [showCode,setShowCode]=useState('')
 const [agreement,setAgreement]=useState(false)
 const [chat,setChat]=useState(false)
 const [summary,setSummary]=useState(false)
 const path='/bookings/'+b.id
 useEffect(()=>{setShowCode('');setShowContact(false);setShowPhone(false);setChat(false)},[b.state,b.consented,b.phone_consented])
 const status=(name:string,agree=false,reason='')=>action.run(path+'/status',{action:name,agree,reason})
 return <article className="panel trip-card"><div className="ride-meta"><div className="identity"><Avatar name={b.peer_alias}/><div><h3>{b.campus_name}</h3><p>{b.as_driver?'Rider':'Driver'} · {b.peer_alias}</p></div></div><Badge tone={['confirmed','completed'].includes(b.state)?'green':'neutral'}>{bookingLabel(b.state)}</Badge></div>
 <p className="route-summary"><CalendarDays size={16}/> {dateLabel(b.day)} · {direction(b.direction)} · {clock(b.trip_start)}–{clock(b.trip_end)}</p>
 {b.stop_name&&<p className="pickup-position">Pickup: {b.stop_name} · stop {b.pickup_sequence} of {b.pickup_stop_count} along the route</p>}
 {b.fare_paise!==null&&<p><b>{money(b.fare_paise)}</b> <span className="muted">agreed contribution estimate</span></p>}
 <Button kind="secondary" onClick={()=>setDetail(true)}>View trip <ArrowRight size={16}/></Button>
 {detail&&<Modal title={b.campus_name} description={dateLabel(b.day)+' · '+clock(b.trip_start)+'–'+clock(b.trip_end)} open onOpenChange={open=>{setDetail(open);if(!open){setShowCode('');setShowContact(false);setConfirm(false)}}}>
 {stages.includes(b.state)&&<ol className="progress trip-progress">{stages.map((s,i)=><li key={s} aria-current={s===b.state?'step':undefined}><b>{i+1}</b>{s}</li>)}</ol>}
 <p>{bookingLabel(b.state)} · {b.peer_alias}{b.model?' · '+b.colour+' '+b.model:''}</p>{b.reason&&<p className="muted">{b.reason}</p>}
 {Boolean(b.reconfirm)&&<p className="notice">The driver needs to reconfirm this journey after a calendar change.</p>}
 {b.fare_paise!==null&&<p><strong>{money(b.fare_paise)}</strong> estimated contribution. The amount was snapshotted on acceptance.</p>}
 {b.state==='requested'&&b.as_driver&&<div className="actions"><Button disabled={action.pending} onClick={()=>status('accept')}>Accept seat</Button><Button kind="secondary" disabled={action.pending} onClick={()=>status('decline')}>Decline</Button></div>}
 {b.state==='accepted'&&!b.as_driver&&<div className="form-stack">{b.confirm_by!==null&&<p>Confirm by <strong>{new Intl.DateTimeFormat('en-IN',{dateStyle:'medium',timeStyle:'short',timeZone:'Asia/Kolkata'}).format(b.confirm_by*1000)} IST</strong>.</p>}<Check checked={agreement} onChange={e=>setAgreement(e.target.checked)}>I agree to this ride and contribution estimate.</Check><Button disabled={!agreement||action.pending} onClick={()=>status('confirm',true)}>Confirm booking</Button></div>}
 {['confirmed','boarded'].includes(b.state)&&<><div className="inset"><h4>Contact sharing</h4><p className="muted">Only the two participants can share an address or exchange pickup updates. Either can withdraw at any time.</p><div className="actions"><Button kind="secondary" disabled={action.pending} onClick={()=>{setShowContact(false);setChat(false);void action.run(path+'/consent',{share:!b.consented})}}>{b.consented?'Withdraw email consent':'Consent to share email'}</Button>{b.consented&&<><Button kind="quiet" onClick={()=>setShowContact(!showContact)}>{showContact?'Hide email':'Check shared email'}</Button><Button kind="quiet" onClick={()=>setChat(!chat)}>{chat?'Hide pickup updates':'Pickup updates'}</Button></>}</div>{showContact&&b.consented&&<Contact id={b.id}/>}<div className="inset"><h4>Phone sharing</h4><p className="muted">This opt-in is independent of email. Add or remove your number in Account settings.</p><div className="actions"><Button kind="secondary" disabled={action.pending} onClick={()=>{setShowPhone(false);void action.run(path+'/phone-consent',{share:!b.phone_consented})}}>{b.phone_consented?'Withdraw phone consent':'Consent to share phone'}</Button>{b.phone_consented&&<Button kind="quiet" onClick={()=>setShowPhone(!showPhone)}>{showPhone?'Hide phone':'Check mutual phone'}</Button>}</div>{showPhone&&b.phone_consented&&<SharedPhone id={b.id}/>}</div></div>{chat&&b.consented&&<Conversation id={b.id}/>}
 <Button kind="quiet" onClick={()=>setSummary(!summary)}>{summary?'Hide trip summary':'Show shareable trip summary'}</Button>{summary&&<div className="inset"><Field label="Summary to share manually"><textarea readOnly value={'BMSMiles · '+dateLabel(b.day)+' · '+direction(b.direction)+' · '+clock(b.trip_start)+'–'+clock(b.trip_end)+' · '+b.campus_name}/></Field><small>Share with someone you trust. This summary contains no live location or contact details.</small></div>}</>}
 {b.state==='confirmed'&&!b.reconfirm&&<div className="inset"><h4>Boarding</h4>{b.as_driver?<form className="inline-form" onSubmit={e=>{e.preventDefault();void action.run(path+'/board',{code:new FormData(e.currentTarget).get('code')})}}><Field label="Passenger code"><input name="code" inputMode="numeric" required pattern="[0-9]{6}"/></Field><Button disabled={action.pending}>Confirm boarding</Button></form>:<><Button kind="secondary" disabled={action.pending} onClick={async()=>{const x=await action.run<{code:string}>(path+'/boarding-code',undefined,'POST','');setShowCode(x?.code||'')}}>Get boarding code</Button>{showCode&&<p className="code" aria-live="polite">{showCode}</p>}</>}</div>}
 {b.state==='boarded'&&<Button disabled={action.pending} onClick={()=>action.run(path+'/arrive',undefined,'POST','Arrival recorded. Both participants must confirm.')}>Confirm arrival</Button>}
 {b.state==='completed'&&<><form className="inline-form" onSubmit={e=>{e.preventDefault();void action.run(path+'/rating',{score:+String(new FormData(e.currentTarget).get('score'))})}}><Field label="Private rating"><select name="score">{[5,4,3,2,1].map(s=><option key={s}>{s}</option>)}</select></Field><Button disabled={action.pending} kind="secondary">Submit rating</Button></form>{net?.settlement&&<Settlement id={b.id} driver={b.as_driver}/>}</>}
 {isOpen(b.state)&&<details className="inset"><summary>Cancellation</summary><form className="inline-form" onSubmit={e=>{e.preventDefault();void status('cancel',false,String(new FormData(e.currentTarget).get('reason')||''))}}><Field label="Reason (optional)"><input name="reason" maxLength={180}/></Field><Button kind="danger" disabled={action.pending}>Cancel booking</Button></form>{b.state==='confirmed'&&<Button kind="quiet" disabled={action.pending} onClick={()=>status('no_show')}>Record no-show</Button>}</details>}
 {['cancelled','declined','expired','no_show'].includes(b.state)&&<Button kind="secondary" asChild><Link to="/find" onClick={()=>setDetail(false)}>Find a replacement ride</Link></Button>}
 <details className="inset"><summary><Flag size={15}/> Report a concern</summary><form className="form-stack" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);void action.run(path+'/report',{category:f.get('category'),description:f.get('description')},'POST','Report sent to the restricted review queue.')}}><Field label="Category"><select name="category">{categories.map(c=><option key={c}>{c}</option>)}</select></Field><Field label="What happened?"><textarea name="description" maxLength={1000} required/></Field><Button disabled={action.pending}>Send report</Button></form></details>
 {!confirm?<Button kind="quiet" onClick={()=>setConfirm(true)}>Block this commuter</Button>:<div className="notice"><span>This hides their eligible matches and removes contact access.</span><Button kind="danger" disabled={action.pending} onClick={()=>{setShowContact(false);void action.run(path+'/block');setConfirm(false)}}>Confirm block</Button></div>}
 <Feedback {...action}/>
 </Modal>}
 </article>
}
export function TripsPage(){
 const [params]=useSearchParams()
 const [tab,setTab]=useState(params.get('tab')||'upcoming')
 const [page,setPage]=useState(0)
 const data=useTrips(page)
 const tabs=[['upcoming','Upcoming'],['requests','Requests'],['offered','Offered'],['history','Past']]
 const results=data.data?.bookings.filter(booking=>bookingTab(booking.state)===tab)??[]
 return <section className="wrap commute-page"><Heading eyebrow="YOUR JOURNEYS" title="My trips" description="Review requests, upcoming bookings and offered journeys." action={<Button asChild><Link to="/offer">Offer a ride</Link></Button>}/><div className="tabbar">{tabs.map(([key,label])=><button key={key} aria-pressed={tab===key} onClick={()=>{setTab(key);setPage(0)}}>{label}</button>)}</div>
 {data.isPending?<Loading/>:data.error?<Feedback error={data.error.message}/>:tab==='offered'&&data.data?.rides.length?data.data.rides.map(ride=><Offered key={ride.id} ride={ride}/>):tab!=='offered'&&results.length?results.map(b=><BookingCard key={b.id} booking={b}/>):<Empty title="No journeys in this view"><p>Search for a campus ride or publish your own offer.</p><Button kind="secondary" asChild><Link to="/find">Find a ride</Link></Button></Empty>}
 {(page>0||data.data?.bookings.length===30||data.data?.rides.length===15)&&<div className="actions"><Button kind="secondary" disabled={page===0} onClick={()=>setPage(page-1)}>Previous page</Button><Button kind="secondary" onClick={()=>setPage(page+1)}>Next page</Button></div>}
 </section>
}
export function Schedule(){
 const net=useNetwork().data
 const data=useQuery({queryKey:['schedule'],queryFn:()=>api<{templates:{id:number;direction:string;start_min:number;end_min:number;active:number;weekdays:number}[];calendar:{day:string;label:string;kind:string}[]}>('/schedule')})
 const action=useAction()
 return <section className="wrap commute-page"><Heading eyebrow="PLAN AHEAD" title="My schedule" description="Manage recurring rides and date exceptions." action={<Button asChild><Link to="/offer">Create a schedule</Link></Button>}/>
 {data.isPending?<Loading/>:data.error?<Feedback error={data.error.message}/>:!data.data?.templates.length?<Empty title="No recurring offers yet"><p>Choose weekdays when publishing an offer.</p></Empty>:data.data.templates.map(t=><article className="panel trip-card" key={t.id}><h3>{direction(t.direction)} · {clock(t.start_min)}–{clock(t.end_min)}</h3><p>{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].filter((_,i)=>t.weekdays&(1<<i)).join(' · ')}</p>{t.active?<><form className="inline-form" onSubmit={e=>{e.preventDefault();void action.run('/schedule/'+t.id+'/skip',{day:new FormData(e.currentTarget).get('day')})}}><Field label="Skip one date"><input name="day" min={net?.today} type="date" required/></Field><Button kind="secondary" disabled={action.pending}>Skip date</Button></form><Button kind="quiet" disabled={action.pending} onClick={()=>action.run('/schedule/'+t.id+'/stop')}>Stop future generation</Button></>:<Badge>Generation stopped</Badge>}</article>)}
 <Feedback {...action}/><section className="panel"><h2>Academic calendar</h2>{data.data?.calendar.length?data.data.calendar.map(item=><p key={item.day}>{dateLabel(item.day)} · {item.label} · {item.kind}</p>):<p className="muted">No upcoming campus entries.</p>}</section></section>
}
export function LegacyMatches(){
 const recommendations=useQuery({queryKey:['matches'],queryFn:()=>api<{recommendation:{title:string;reason:string}|null;matches:{user_id:number;alias:string;zone_name:string;arrival_start:number;arrival_end:number;assessment:{score:number;reasons:string[]}}[]}>('/matches')})
 const requests=useQuery({queryKey:['requests'],queryFn:()=>api<{id:number;alias:string;status:string;incoming:number;zone_name:string;arrival_start:number;arrival_end:number}[]>('/requests')})
 const action=useAction()
 const [contact,setContact]=useState<number|null>(null)
 return <section className="wrap commute-page"><Heading title="Commute matches" description="Profile-based matching and the original mutual consent requests."/><section className="panel"><h2>{recommendations.data?.recommendation?.title||'Recommended commute'}</h2><p>{recommendations.data?.recommendation?.reason||'Save your commute profile to get a recommendation.'}</p></section>
 <h2>Compatible commuters</h2>{recommendations.data?.matches.map(m=><article key={m.user_id} className="panel trip-card"><h3>{m.alias} · {m.zone_name}</h3><p>{clock(m.arrival_start)}–{clock(m.arrival_end)} · {m.assessment.score}/100</p><p>{m.assessment.reasons.join(' · ')}</p><Button disabled={action.pending} onClick={()=>action.run('/matches/'+m.user_id+'/request')}>Request and give consent</Button></article>)}{!recommendations.data?.matches.length&&<p className="muted">No new compatible commuters.</p>}
 <h2>Match requests</h2>{!requests.data?.length&&<p className="muted">No pending or previous requests.</p>}{requests.data?.map(r=><article key={r.id} className="panel trip-card"><h3>{r.alias} · {r.zone_name}</h3><Badge>{r.status}</Badge>{r.status==='pending'&&r.incoming?<div className="actions"><Button disabled={action.pending} onClick={()=>action.run('/requests/'+r.id+'/accept')}>Accept and share email</Button><Button kind="secondary" disabled={action.pending} onClick={()=>action.run('/requests/'+r.id+'/decline')}>Decline</Button></div>:r.status!=='rejected'&&<div className="actions">{r.status==='accepted'&&<Button kind="secondary" onClick={()=>setContact(contact===r.id?null:r.id)}>Check shared email</Button>}<Button kind="quiet" disabled={action.pending} onClick={()=>{setContact(null);void action.run('/requests/'+r.id+'/withdraw')}}>{r.status==='pending'?'Cancel request':'Withdraw consent'}</Button></div>}{r.status==='accepted'&&contact===r.id&&<Contact id={r.id} legacy/>}</article>)}<Feedback error={recommendations.error?.message||requests.error?.message||action.error} message={action.message}/></section>
}
export function Notifications(){
 const action=useAction()
 const data=useQuery({queryKey:['notifications'],queryFn:()=>api<{items:{id:number;message:string;read_at:string|null;created_at:string}[];preferences:{reminders:number;email_notifications:number;quiet_start:number|null;quiet_end:number|null}|null}>('/notifications')})
 return <section className="wrap narrow"><Heading eyebrow="UPDATES" title="Notifications" description="Updates about your bookings, calendar and upcoming journeys." action={<Button kind="secondary" disabled={action.pending} onClick={()=>action.run('/notifications/read')}>Mark all as read</Button>}/>
 {data.isPending?<Loading/>:data.data?.items.length?data.data.items.map(i=><article className="panel notification" key={i.id}><span className="icon-box"><Bell size={18}/></span><div><b>{i.message}</b><small>{i.created_at} UTC</small></div>{!i.read_at&&<Badge tone="green">New</Badge>}</article>):<Empty title="You’re all caught up"/>}
 <details className="panel"><summary>Reminder preferences</summary><form key={JSON.stringify(data.data?.preferences)} className="form-stack" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);const time=(v:FormDataEntryValue|null)=>v?minutes(String(v)):null;void action.run('/notifications/preferences',{reminders:f.has('reminders'),email_notifications:f.has('email_notifications'),quiet_start:time(f.get('start')),quiet_end:time(f.get('end'))},'PUT')}}><Check name="reminders" defaultChecked={data.data?.preferences?.reminders!==0}>Show ride reminders</Check><Check name="email_notifications" defaultChecked={data.data?.preferences?.email_notifications!==0}>Email me about my rides</Check><div className="form-grid"><Field label="Quiet hours start"><input name="start" type="time" defaultValue={data.data?.preferences?.quiet_start!=null?clock(data.data.preferences.quiet_start):undefined}/></Field><Field label="Quiet hours end"><input name="end" type="time" defaultValue={data.data?.preferences?.quiet_end!=null?clock(data.data.preferences.quiet_end):undefined}/></Field></div><Button disabled={action.pending}>Save preferences</Button></form></details><Feedback error={data.error?.message||action.error} message={action.message}/></section>
}
export function Safety(){
 const member=useMember().data
 const net=useNetwork().data
 const action=useAction()
 const blocks=useQuery({queryKey:['blocks'],queryFn:()=>api<{id:number;alias:string}[]>('/blocks'),enabled:member?.role==='commuter'})
 return <section className="wrap narrow"><Heading eyebrow="TRUST & SAFETY" title="Safety centre" description="Know what to check before getting in, and how to report a concern."/><div className="panel reading"><ShieldCheck size={28}/><h2>Before you board</h2><p>Meet at the approved stop. Confirm the vehicle details and keep your boarding code private until you are with the driver. For a two-wheeler ride, both people need helmets.</p><h2>Report a concern</h2><p>Open the booking in My trips and use its report control. Reports go to the restricted moderation queue.</p>{member?.role==='commuter'&&<Button asChild><Link to="/trips"><Ticket size={17}/> My trips</Link></Button>}</div><div className="panel reading"><h2>Emergency and campus contacts</h2><p>For an emergency in India, call <a href="tel:112">112 — Emergency Response Support System</a>.</p>{net?.safety_contacts.campus_security_phone&&<p>Campus security: <a href={'tel:'+net.safety_contacts.campus_security_phone.replace(/[^+0-9]/g,'')}>{net.safety_contacts.campus_security_phone}</a></p>}{net?.safety_contacts.transport_office_email&&<p>Campus transport office: <a href={'mailto:'+net.safety_contacts.transport_office_email}>{net.safety_contacts.transport_office_email}</a></p>}<p className="muted">Campus contacts appear only when configured by the operator. BMSMiles does not send an SOS alert or dispatch emergency help.</p></div>
 {member?.role==='commuter'&&<section className="panel"><h2>Blocked commuters</h2>{blocks.data?.length?blocks.data.map(peer=><div className="spread" key={peer.id}><span>{peer.alias}</span><Button kind="secondary" disabled={action.pending} onClick={()=>action.run('/blocks/'+peer.id,undefined,'DELETE')}>Unblock</Button></div>):<p className="muted">No blocked commuters.</p>}<Feedback error={blocks.error?.message||action.error} message={action.message}/></section>}</section>
}

