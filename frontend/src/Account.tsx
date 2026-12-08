import {useEffect,useState} from 'react'
import {ArrowRight,Bell,Bike,CalendarDays,CarFront,Leaf,ShieldCheck,UserRound} from 'lucide-react'
import {Link,Navigate,useNavigate,useSearchParams} from 'react-router-dom'
import {useQuery,useQueryClient} from '@tanstack/react-query'
import {api,setCsrf,useAction,useMember,useNetwork,useProfile,useVehicles,type Network,type Preferences,type Profile} from './api'
import {Avatar,Badge,Button,Check,Empty,Feedback,Field,Heading,LinkRow,Loading,Modal} from './components'
import {DayPicker} from './Rides'
import {inputClock,minutes,mode} from './utils'
import {normalizeInstitutionalId,validInstitutionalId} from './institutional-id'

function RideAccess(){
 const net=useNetwork().data
 const member=useMember().data
 const action=useAction()
 const [code,setCode]=useState('')
 const [identity,setIdentity]=useState('')
 const normalized=normalizeInstitutionalId(identity)
 const identityValid=!!normalized&&validInstitutionalId(normalized,member?.category||null,net?.demo||false)
 if(!member||!net)return <Loading/>
 const emailVerified=net.demo?member.demo_verified:member.email_verified
 const canVerifyEmail=net.demo?net.demo_codes:net.smtp
 return <div className="panel form-stack"><h2>Ride access</h2><div className="actions"><Badge tone={emailVerified?'green':'neutral'}>{net.demo?(emailVerified?'Demo code verified':'Demo code pending'):(emailVerified?'Email verified':'Email not verified')}</Badge><Badge tone={member.roster?'green':'neutral'}>{member.roster?'Roster active':'Roster not matched'}</Badge><Badge tone={member.identity?'green':'neutral'}>{member.identity?'Campus ID matched':'Campus ID pending'}</Badge></div>
 {!emailVerified&&canVerifyEmail&&<><div><Button kind="secondary" disabled={action.pending} onClick={async()=>{const value=await action.run<{demo_code?:string}>('/verification/issue',undefined,'POST',net.demo_codes?'Demo code generated.':'Check your college inbox.');setCode(value?.demo_code||'')}}>{net.demo_codes?'Generate demo code':'Send verification code'}</Button></div>
 {code&&<div className="notice"><div><span>Synthetic code for this session</span><b className="code"> {code}</b></div></div>}
 <form className="inline-form" onSubmit={async e=>{e.preventDefault();const f=new FormData(e.currentTarget);if(await action.run('/verification/redeem',{code:f.get('code')}))setCode('')}}><Field label="Verification code"><input name="code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required autoComplete="one-time-code"/></Field><Button disabled={action.pending}>Verify code</Button></form></>}
 <p className="muted">College email <strong>{member.college_email}</strong></p>
 {!emailVerified&&!canVerifyEmail&&<p className="muted">{net.demo?'Demo verification is disabled on this installation.':'College email verification is unavailable on this installation.'}</p>}
 {!member.roster&&<p className="muted">Your college email has no active roster match. Ask your campus mobility administrator to check the approved roster.</p>}
 {!member.identity&&<form className="inline-form" onSubmit={e=>{e.preventDefault();if(identityValid)void action.run('/verification/identity',{identity_id:normalized})}}><Field label={member.category==='student'?'University Seat Number (USN)':member.category==='faculty'||member.category==='staff'?'Employee ID':'USN or employee ID'} help="Enter your institutional ID, for example 1BY24CS121. Uppercase and lowercase letters are accepted."><input name="identity" value={identity} onChange={e=>setIdentity(normalizeInstitutionalId(e.target.value))} placeholder={member.category==='student'?'1BY24CS121':'Employee ID or 1BY24CS121'} autoCapitalize="characters" autoCorrect="off" spellCheck={false} maxLength={32} required aria-invalid={!!identity&&!identityValid}/></Field><Button kind="secondary" disabled={action.pending||!identityValid}>Verify campus ID</Button></form>}
 {!member.identity&&identity&&<p className={identityValid?'notice':'muted'} role="status">{identityValid?'ID format looks valid. Campus membership is checked separately against the active roster.':'Enter a valid ID. Student USNs use 1BY, 1TD, 1TE or 1TEAI, a two-digit year, two letters and three digits. Faculty and staff may use an existing employee ID format.'}</p>}
 {member.campus_verified&&!member.commute_configured&&<Link className="text-link" to="/onboarding">Continue to commute setup</Link>}
 {net.real_enabled&&!net.demo&&!member.adult&&<Button kind="secondary" disabled={action.pending} onClick={()=>action.run('/verification/adult')}>I confirm I am 18 or older</Button>}
 <Feedback {...action}/></div>
}
const modeChoices=[['bus','Bus'],['metro','Metro'],['walk','Walk'],['cycle','Cycle'],['car','Car'],['bike','Two-wheeler']]
function ProfileForm({net,profile,next}:{net:Network;profile:Profile|null;next?:()=>void}){
 const action=useAction()
 const [vehicle,setVehicle]=useState(profile?.vehicle_type||'')
 function text(f:FormData,key:string){return String(f.get(key)||'')}
 return <form className="panel form-stack" onSubmit={async e=>{
  e.preventDefault();const f=new FormData(e.currentTarget)
  const result=await action.run('/profile',{alias:text(f,'alias'),campus_role:text(f,'campus_role'),zone_id:text(f,'zone_id'),arrival_start:minutes(text(f,'arrival_start')),arrival_end:minutes(text(f,'arrival_end'),true),departure_start:minutes(text(f,'departure_start')),departure_end:minutes(text(f,'departure_end'),true),current_mode:text(f,'current_mode'),vehicle_type:vehicle||null,fuel_type:vehicle?text(f,'fuel_type'):null,mileage_km_per_litre:vehicle?+text(f,'mileage'):null,seats_offered:+text(f,'offered'),seats_needed:+text(f,'needed'),willing_to_switch:f.has('switch')},'PUT')
  if(result)next?.()
 }}><h2>Commute profile</h2><Field label="Display alias" help="Use a nickname. Keep your contact details private."><input name="alias" defaultValue={profile?.alias} maxLength={40} required/></Field>
 <div className="form-grid"><Field label="Campus profile category"><select name="campus_role" defaultValue={profile?.campus_role||'student'}><option value="student">Student</option><option value="staff">Faculty / staff</option></select></Field><Field label="Residential zone"><select name="zone_id" defaultValue={profile?.zone_id||net.zones[0].id}>{net.zones.map(z=><option key={z.id} value={z.id}>{z.name}</option>)}</select></Field></div>
 <div className="form-grid">{[['arrival_start','Arrival starts',profile?.arrival_start??510],['arrival_end','Arrival ends',profile?.arrival_end??540],['departure_start','Departure starts',profile?.departure_start??960],['departure_end','Departure ends',profile?.departure_end??990]].map(([key,title,value])=><Field key={key} label={String(title)}><input name={String(key)} type="time" defaultValue={inputClock(+value)} required/></Field>)}</div>
 <div className="form-grid"><Field label="Current travel mode"><select name="current_mode" defaultValue={profile?.current_mode||'bus'}>{modeChoices.map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></Field><Field label="Baseline vehicle"><select value={vehicle} onChange={e=>setVehicle(e.target.value)}><option value="">None</option><option value="car">Car</option><option value="bike">Two-wheeler</option></select></Field></div>
 {vehicle&&<div className="form-grid"><Field label="Baseline fuel"><select name="fuel_type" defaultValue={profile?.fuel_type||'petrol'}><option value="petrol">Petrol</option><option value="diesel">Diesel</option></select></Field><Field label="Mileage km/L"><input type="number" name="mileage" min=".1" step=".1" required defaultValue={profile?.mileage_km_per_litre||15}/></Field></div>}
 <details><summary>Pairwise matching preferences</summary><div className="form-grid"><Field label="Seats offered"><input name="offered" type="number" min="0" max="8" defaultValue={profile?.seats_offered||0}/></Field><Field label="Seats needed"><input name="needed" type="number" min="0" max="8" defaultValue={profile?.seats_needed||0}/></Field></div><Check name="switch" defaultChecked={profile?.willing_to_switch}>Open to switching travel mode</Check></details>
 <Feedback {...action}/><Button disabled={action.pending}>Save commute profile <ArrowRight size={17}/></Button></form>
}
function PreferenceForm({net,profile,pref,next}:{net:Network;profile:Profile|null;pref:Preferences|null;next?:()=>void}){
 const action=useAction()
 const [days,setDays]=useState(pref?.weekdays||31)
 if(!profile)return <Empty title="Save a commute profile first"/>
 return <form className="panel form-stack" onSubmit={async e=>{e.preventDefault();const f=new FormData(e.currentTarget);const value=await action.run('/profile/preferences',{role:f.get('role'),weekdays:days,vehicle_kind:f.get('kind')||null,wait_minutes:+String(f.get('wait')),no_smoking:f.has('smoke'),preferred_stop_id:f.get('stop')?+String(f.get('stop')):null},'PUT');if(value)next?.()}}><h2>Commute preferences</h2>
 <Field label="How will you use BMSMiles?"><select name="role" defaultValue={pref?.role||'both'}><option value="both">Rider and driver</option><option value="rider">Rider</option><option value="driver">Driver</option></select></Field><Field label="Preferred pickup stop"><select name="stop" defaultValue={pref?.preferred_stop_id??''}><option value="">No preference</option>{net.stops.filter(p=>p.zone_id===profile.zone_id).map(p=><option value={p.id} key={p.id}>{p.name}</option>)}</select></Field>
 <span className="field-title">Available weekdays</span><DayPicker value={days} onChange={setDays}/><Field label="Preferred vehicle"><select name="kind" defaultValue={pref?.vehicle_kind||''}><option value="">Any</option><option value="car">Car</option><option value="bike">Two-wheeler</option></select></Field><Field label="Preferred wait (minutes)"><input type="number" name="wait" min="0" max="60" defaultValue={pref?.wait_minutes??10}/></Field><Check name="smoke" defaultChecked={pref?.no_smoking!==false}>Prefer smoke-free journeys</Check><p className="muted">Waiting and smoke preferences are for coordination.</p><Feedback {...action}/><Button disabled={action.pending||!days}>Save preferences</Button></form>
}
function PhoneSettings(){
 const action=useAction()
 const current=useQuery({queryKey:['phone'],queryFn:()=>api<{phone:string|null}>('/profile/phone')})
 const [phone,setPhone]=useState('')
 useEffect(()=>{if(current.data)setPhone(current.data.phone||'')},[current.data])
 return <section className="inset form-stack"><h3>Optional phone number</h3><p>Phone sharing is separate from email consent. Your number is shown only to the other participant after both of you consent for a confirmed ride.</p><form className="inline-form" onSubmit={async e=>{e.preventDefault();await action.run('/profile/phone',{phone},'PUT','Phone saved. Sharing stays off until you opt in for a ride.')}}><Field label="Phone in international format" help="Example: +919876543210"><input type="tel" inputMode="tel" autoComplete="tel" value={phone} onChange={e=>setPhone(e.target.value)} maxLength={32}/></Field><Button disabled={action.pending||!phone.trim()}>Save phone</Button></form><Button kind="quiet" disabled={action.pending||!current.data?.phone} onClick={async()=>{if(await action.run('/profile/phone',{phone:null},'PUT','Phone removed and all trip phone sharing withdrawn.'))setPhone('')}}>Remove phone</Button><Feedback error={current.error?.message||action.error} message={action.message}/></section>
}
export function Account(){
 const net=useNetwork().data
 const member=useMember().data
 const p=useProfile().data
 const action=useAction()
 const client=useQueryClient()
 const navigate=useNavigate()
 const [searchParams,setSearchParams]=useSearchParams()
 const requestedPanel=searchParams.get('panel')
 const [confirm,setConfirm]=useState<string|null>(null)
 if(!net||!member||!p)return <Loading/>
 const ridesEnabled=net.demo?net.demo_codes:net.real_enabled
 if(requestedPanel==='verification'&&!ridesEnabled)
  return <Navigate to={member.commute_configured?'/account':'/onboarding'} replace/>
 const tabs=[['profile','Profile'],['preferences','Preferences'],['security','Security']]
 if(ridesEnabled)tabs.push(['verification','Ride access'])
 const panel=tabs.some(([id])=>id===requestedPanel)?requestedPanel:'profile'
 return <section className="wrap account-page"><Heading eyebrow="YOUR ACCOUNT" title="Profile and settings"/><div className="settings-layout"><aside className="panel settings-nav"><div className="identity"><Avatar name={member.alias||'BMSMiles'}/><div><b>{member.alias||'Campus commuter'}</b><span>{member.eligible?'Eligible for rides':member.commute_configured?'Commute setup complete':'Commute setup pending'}</span></div></div><div className="tabbar">{tabs.map(([id,label])=><button key={id} aria-pressed={panel===id} onClick={()=>setSearchParams({panel:id},{replace:true})}>{label}</button>)}</div>
 <LinkRow to="/onboarding" title="Set up your commute" detail="Role, route and schedule"/><LinkRow to="/vehicles" title="Vehicles" detail="Car and bike reviews" icon={<CarFront size={18}/>}/><LinkRow to="/schedule" title="My schedule" detail="Recurring commutes" icon={<CalendarDays size={18}/>}/><LinkRow to="/matches" title="Commute matches" detail="Pairwise matches and requests" icon={<UserRound size={18}/>}/><LinkRow to="/notifications" title="Notifications" detail="Booking and calendar updates" icon={<Bell size={18}/>}/><LinkRow to="/impact" title="My impact" detail="Journey history and estimates" icon={<Leaf size={18}/>}/><LinkRow to="/safety" title="Safety centre" detail="Reporting and blocked commuters" icon={<ShieldCheck size={18}/>}/><Button kind="quiet" disabled={action.pending} onClick={async()=>{try{await api('/auth/logout','POST');setCsrf('');client.clear();navigate('/signin',{replace:true})}catch{setConfirm(null)}}}>Sign out</Button></aside>
 <div>{panel==='profile'?<ProfileForm net={net} profile={p.profile}/>:panel==='verification'?<RideAccess/>:panel==='preferences'?<PreferenceForm net={net} profile={p.profile} pref={p.preferences}/>:<section className="panel form-stack"><h2>Account security</h2><PhoneSettings/><p>These actions require your current password.</p><div className="actions"><Button kind="secondary" onClick={()=>setConfirm('password')}>Change password</Button><Button kind="secondary" onClick={()=>setConfirm('deactivate')}>Deactivate account</Button><Button kind="danger" onClick={()=>setConfirm('delete')}>Delete my data</Button></div></section>}</div></div>
 {confirm&&<Modal title={confirm==='delete'?'Permanently delete your account?':confirm==='deactivate'?'Deactivate your account?':'Change your password'} description={confirm==='delete'?'Your account and linked personal records will be removed.':confirm==='deactivate'?'Upcoming commitments will be closed as applicable.':'You will need to sign in again after this change.'} open onOpenChange={open=>!open&&setConfirm(null)}><form className="form-stack" onSubmit={async e=>{e.preventDefault();const f=new FormData(e.currentTarget);if(await action.run('/profile/'+confirm,{password:f.get('password'),...confirm==='password'&&{new_password:f.get('new_password')}})){setCsrf('');client.clear();navigate('/signin',{replace:true})}}}><Field label="Current password"><input type="password" name="password" maxLength={72} required/></Field>{confirm==='password'?<Field label="New password"><input type="password" name="new_password" minLength={10} maxLength={72} required/></Field>:<Check required>I understand and confirm this action.</Check>}<Feedback {...action}/><Button kind={confirm==='delete'?'danger':'primary'} disabled={action.pending}>Confirm</Button></form></Modal>}</section>
}
export function Vehicles(){
 const vehicles=useVehicles()
 const action=useAction()
 const [kind,setKind]=useState('car')
 return <section className="wrap narrow"><Heading eyebrow="DRIVER PROFILE" title="My vehicles" description="Add a car or two-wheeler. An administrator must record both reviews before it can be used in an offer."/>
 {vehicles.isPending?<Loading/>:vehicles.data?.length?vehicles.data.map(v=><article className="panel trip-card ride-meta" key={v.id}><div className="identity"><span className="icon-box">{v.kind==='bike'?<Bike size={19}/>:<CarFront size={19}/>}</span><div><h3>{v.model}</h3><p>{mode(v.kind)} · {v.colour} · {v.passenger_capacity} passenger seats</p></div></div><div><Badge tone={v.vehicle_review_until?'green':'neutral'}>Vehicle {v.vehicle_review_until||'pending'}</Badge><Badge tone={v.licence_review_until?'green':'neutral'}>Licence {v.licence_review_until||'pending'}</Badge></div></article>):<Empty title="No vehicles yet"><p>You can still use BMSMiles as a rider.</p></Empty>}
 <form className="panel form-stack" onSubmit={async e=>{e.preventDefault();const form=e.currentTarget;const f=new FormData(form);if(await action.run('/vehicles',{kind,model:f.get('model'),colour:f.get('colour'),registration:f.get('registration'),seats:+String(f.get('seats')),fuel:f.get('fuel'),mileage:+String(f.get('mileage'))}))form.reset()}}><h2>Add a vehicle</h2>
 <div className="form-grid"><Field label="Vehicle type"><select value={kind} onChange={e=>setKind(e.target.value)}><option value="car">Car</option><option value="bike">Two-wheeler</option></select></Field><Field label="Make and model"><input name="model" maxLength={80} required/></Field><Field label="Colour"><input name="colour" maxLength={32} required/></Field><Field label="Registration identifier (private)"><input name="registration" maxLength={26} required/></Field><Field label="Passenger seats"><input key={kind} type="number" name="seats" min="1" max={kind==='bike'?1:8} defaultValue="1" required/></Field><Field label="Fuel"><select name="fuel"><option value="petrol">Petrol</option><option value="diesel">Diesel</option></select></Field><Field label="Mileage km/L"><input type="number" name="mileage" min=".1" max="200" step=".1" defaultValue="15" required/></Field></div><Feedback error={vehicles.error?.message||action.error} message={action.message}/><Button disabled={action.pending}>Add vehicle</Button></form>
 </section>
}

