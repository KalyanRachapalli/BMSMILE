import {useEffect,useRef,useState,type FormEvent} from 'react'
import {ArrowRight} from 'lucide-react'
import {Link,useNavigate} from 'react-router-dom'
import {useAction,useMember,useNetwork,useProfile,type Network,type Profile,type Preferences} from './api'
import {Button,Check,Feedback,Field,Heading,Loading,Modal} from './components'
import {DayPicker,weekdays} from './Rides'
import {inputClock,minutes} from './utils'

const steps=[
 ['Role','How do you commute?'],
 ['Location','Where do you commute from?'],
 ['Schedule','When do you commute?'],
 ['Travel','Travel preferences'],
 ['Review','Review and complete'],
] as const
const roles={rider:'Rider',driver:'Driver',both:'Both'}
const destinations={rider:'/find',driver:'/offer',both:'/home'}
const modes={bus:'Bus',metro:'Metro',walk:'Walk',cycle:'Cycle',car:'Car',bike:'Two-wheeler'}
const vehicleChoices={'':'Any',car:'Carpool',bike:'Bikepool'}

function AddPickupStop({zones,initialZone,close,onAdded}:{
 zones:Network['zones']
 initialZone:string
 close:()=>void
 onAdded:(id:number,zone:string)=>void
}){
 const action=useAction()
 const [zone,setZone]=useState(initialZone)
 const [suggestions,setSuggestions]=useState<{id:number;name:string;active:number;match_reason:string}[]>([])
 async function save(event:FormEvent<HTMLFormElement>){
  event.preventDefault()
  const name=String(new FormData(event.currentTarget).get('name')||'')
  const found=await action.run<{id:number;name:string;active:number;match_reason:string}[]>('/pickup-stops/suggestions',{name,zone_id:zone})
  if(!found)return
  if(found.length){setSuggestions(found);return}
  const result=await action.run<{id:number}>('/pickup-stops',{name,zone_id:zone})
  if(result)onAdded(result.id,zone)
 }
 return <Modal title="Add a pickup stop" description="Use the name of a public landmark, such as a bus stop or station entrance. Signed-in commuters can see it. Keep home addresses and contact details private." open onOpenChange={open=>{if(!open&&!action.pending)close()}}>
  <form className="form-stack" onSubmit={save}>
   <Field label="Pickup zone"><select required value={zone} onChange={e=>setZone(e.target.value)}>
    <option value="">Choose a zone</option>
    {zones.map(option=><option key={option.id} value={option.id}>{option.name}</option>)}
   </select></Field>
   <Field label="Public landmark name"><input name="name" maxLength={80} required autoComplete="off"/></Field>
   {suggestions.length>0&&<div className="notice"><p>These stops may already cover this location. Choose an active one to reuse it.</p>{suggestions.map(stop=>stop.active?<Button key={stop.id} type="button" kind="secondary" onClick={()=>onAdded(stop.id,zone)}>{stop.name} · {stop.match_reason}</Button>:<p key={stop.id}>{stop.name} is inactive. Ask an administrator to review it.</p>)}</div>}
   <Feedback error={action.error}/>
   <Button type="submit" disabled={action.pending}>Save pickup stop</Button>
  </form>
 </Modal>
}

export default function Onboarding(){
 const network=useNetwork()
 const saved=useProfile()
 const error=network.error||saved.error
 if(error)return <section className="wrap narrow"><Feedback error={error.message}/><Button onClick={()=>{void network.refetch();void saved.refetch()}}>Try again</Button></section>
 if(!network.data||!saved.data)return <Loading/>
 return <CommuteSetup network={network.data} {...saved.data}/>
}

function CommuteSetup({network,profile,preferences}:{network:Network;profile:Profile|null;preferences:Preferences|null}){
 const navigate=useNavigate()
 const member=useMember().data
 const action=useAction()
 const heading=useRef<HTMLHeadingElement>(null)
 const [step,setStep]=useState(0)
 const [error,setError]=useState('')
 const [addStop,setAddStop]=useState(false)
 const [stopNotice,setStopNotice]=useState('')
 const [draft,setDraft]=useState(()=>{
  const zone=profile?.zone_id||''
  const pickup=network.stops.find(stop=>stop.id===preferences?.preferred_stop_id&&stop.zone_id===zone)
  const campus=network.stops.find(stop=>stop.id===preferences?.preferred_campus_id&&stop.zone_id===null)
  const role:keyof typeof roles=preferences?.role==='rider'||preferences?.role==='driver'?preferences.role:'both'
  return {
   role,
   zone,pickup:String(pickup?.id??''),campus:String(campus?.id??''),
   days:preferences?.weekdays??31,arrivalStart:inputClock(profile?.arrival_start??510),
   arrivalEnd:inputClock(profile?.arrival_end??540),departureStart:inputClock(profile?.departure_start??960),
   departureEnd:inputClock(profile?.departure_end??990),mode:profile?.current_mode||'bus',
   vehicle:profile?.vehicle_type||'',fuel:profile?.fuel_type||'petrol',
   mileage:String(profile?.mileage_km_per_litre??15),seatsOffered:String(profile?.seats_offered??0),
   seatsNeeded:String(profile?.seats_needed??0),pool:preferences?.vehicle_kind||'',
   wait:String(preferences?.wait_minutes??10),detour:String(preferences?.preferred_detour_km??''),
   noSmoking:preferences?.no_smoking??true,switchMode:profile?.willing_to_switch??false,
  }
 })
 useEffect(()=>{if(step>0)heading.current?.focus()},[step])
 const update=(values:Partial<typeof draft>)=>setDraft(previous=>({...previous,...values}))
 const role=draft.role
 const drives=role!=='rider'
 const rides=role!=='driver'
 const seatsOffered=drives&&draft.vehicle==='car'?Number(draft.seatsOffered):0
 const seatsNeeded=rides?Number(draft.seatsNeeded):0
 const starts=[minutes(draft.arrivalStart),minutes(draft.departureStart)]
 const ends=[minutes(draft.arrivalEnd,true),minutes(draft.departureEnd,true)]
 const pickups=network.stops.filter(stop=>stop.zone_id===draft.zone)
 const campusPoints=network.stops.filter(stop=>stop.zone_id===null)

 async function advance(event:FormEvent<HTMLFormElement>){
  event.preventDefault()
  setError('')
  if(step===2){
   if(!draft.days){setError('Choose at least one available weekday.');return}
   if(!starts.every((start,index)=>start<ends[index])){
    setError('Each time window must start before it ends.');return
   }
  }
  if(step===3&&seatsOffered&&seatsNeeded){
   setError('For profile matching, choose either seats offered or seats needed. You can still find and offer individual rides.');return
  }
  if(step<steps.length-1){setStep(step+1);return}
  if(action.pending)return
  const vehicle=drives?draft.vehicle:profile?.vehicle_type
  const result=await action.run('/profile/setup',{
   profile:{
    zone_id:draft.zone,arrival_start:starts[0],arrival_end:ends[0],
    departure_start:starts[1],departure_end:ends[1],current_mode:draft.mode,
    vehicle_type:vehicle||null,
    fuel_type:vehicle?(drives?draft.fuel:profile?.fuel_type):null,
    mileage_km_per_litre:vehicle?(drives?Number(draft.mileage):profile?.mileage_km_per_litre):null,
    seats_offered:seatsOffered,seats_needed:seatsNeeded,willing_to_switch:draft.switchMode,
   },
   preferences:{
    role,weekdays:draft.days,vehicle_kind:rides?draft.pool||null:null,wait_minutes:Number(draft.wait),
    no_smoking:draft.noSmoking,preferred_stop_id:draft.pickup?Number(draft.pickup):null,
    preferred_campus_id:draft.campus?Number(draft.campus):null,
    preferred_detour_km:drives?(draft.detour===''?null:Number(draft.detour)):preferences?.preferred_detour_km??null,
   },
  },'PUT')
  if(result)navigate(destinations[role],{replace:true})
 }

 return <section className="wrap narrow">
  <Heading title="Set up your commute" description="Choose how, where and when you travel to campus."/>
  <ol className="progress setup-progress" aria-label="Commute setup progress">
   {steps.map(([label],index)=><li key={label} aria-current={index===step?'step':undefined}><b>{index+1}</b>{label}</li>)}
  </ol>
  <form onSubmit={advance} className="panel form-stack">
   <h2 ref={heading} tabIndex={-1}>{steps[step][1]}</h2>
   {step===0&&<div className="segmented" role="group" aria-label="Commute role">
    <button type="button" aria-pressed={role==='rider'} onClick={()=>update({role:'rider'})}>Rider — find rides</button>
    <button type="button" aria-pressed={role==='driver'} onClick={()=>update({role:'driver'})}>Driver — offer rides</button>
    <button type="button" aria-pressed={role==='both'} onClick={()=>update({role:'both'})}>Both</button>
   </div>}
   {step===1&&<>
    <Field label="Residential zone"><select required value={draft.zone} onChange={e=>update({zone:e.target.value,pickup:''})}>
     <option value="">Choose your zone</option>
     {network.zones.map(zone=><option key={zone.id} value={zone.id}>{zone.name}</option>)}
    </select></Field>
    <Field label="Preferred residential stop"><select value={draft.pickup} onChange={e=>update({pickup:e.target.value})}>
     <option value="">{draft.zone&&!pickups.length?'No pickup stops in this zone yet':'No preference'}</option>
     {pickups.map(stop=><option key={stop.id} value={stop.id}>{stop.name}{stop.community_added?' (commuter added)':''}</option>)}
    </select></Field>
    {(network.demo||member?.campus_verified)&&<div><Button type="button" kind="secondary" onClick={()=>{setStopNotice('');setAddStop(true)}}>Add pickup stop</Button></div>}
    <Feedback message={stopNotice}/>
    <Field label="Preferred campus point" help="Used as a default when you find or offer a ride.">
     <select value={draft.campus} onChange={e=>update({campus:e.target.value})}>
      <option value="">{campusPoints.length?'No preference':'No approved campus points yet'}</option>
      {campusPoints.map(stop=><option key={stop.id} value={stop.id}>{stop.name}</option>)}
     </select>
    </Field>
   </>}
   {step===2&&<>
    <div><span className="field-title">Available weekdays</span><DayPicker value={draft.days} onChange={days=>update({days})}/></div>
    <div className="form-grid">
     <Field label="Arrival window starts"><input type="time" required value={draft.arrivalStart} onChange={e=>update({arrivalStart:e.target.value})}/></Field>
     <Field label="Arrival window ends"><input type="time" required value={draft.arrivalEnd} onChange={e=>update({arrivalEnd:e.target.value})}/></Field>
     <Field label="Departure window starts"><input type="time" required value={draft.departureStart} onChange={e=>update({departureStart:e.target.value})}/></Field>
     <Field label="Departure window ends"><input type="time" required value={draft.departureEnd} onChange={e=>update({departureEnd:e.target.value})}/></Field>
    </div>
    <p className="muted">Use a wider window if your schedule is flexible. Drivers choose whether to repeat a ride when they publish it.</p>
   </>}
   {step===3&&<>
    <div className="form-grid">
     <Field label="Usual travel mode"><select value={draft.mode} onChange={e=>update({mode:e.target.value})}>
      {Object.entries(modes).map(([value,label])=><option key={value} value={value}>{label}</option>)}
     </select></Field>
     {rides&&<Field label="Preferred ride type"><select value={draft.pool} onChange={e=>update({pool:e.target.value})}>
      {Object.entries(vehicleChoices).map(([value,label])=><option key={value} value={value}>{label}</option>)}
     </select></Field>}
    </div>
    {drives&&<>
     <Field label="Vehicle available"><select value={draft.vehicle} onChange={e=>update({vehicle:e.target.value})}>
      <option value="">None yet</option><option value="car">Car</option><option value="bike">Two-wheeler</option>
     </select></Field>
     {draft.vehicle&&<div className="form-grid">
      <Field label="Fuel"><select value={draft.fuel} onChange={e=>update({fuel:e.target.value})}>
       <option value="petrol">Petrol</option><option value="diesel">Diesel</option>
      </select></Field>
      <Field label="Mileage (km/L)"><input type="number" min=".1" step="any" required value={draft.mileage} onChange={e=>update({mileage:e.target.value})}/></Field>
     </div>}
     {draft.vehicle==='car'&&<Field label="Carpool seats offered"><input type="number" required min="0" max="8" value={draft.seatsOffered} onChange={e=>update({seatsOffered:e.target.value})}/></Field>}
     <Field label="Default detour tolerance (km)" help="You can change this for each offer."><input type="number" min="0" max="30" step="any" value={draft.detour} onChange={e=>update({detour:e.target.value})}/></Field>
     <p className="muted">Add your actual vehicle and have it reviewed in My vehicles before publishing an offer.</p>
    </>}
    {rides&&<Field label="Seats needed"><input type="number" required min="0" max="8" value={draft.seatsNeeded} onChange={e=>update({seatsNeeded:e.target.value})}/></Field>}
    <Field label="Preferred pickup wait (minutes)"><input type="number" required min="0" max="60" value={draft.wait} onChange={e=>update({wait:e.target.value})}/></Field>
    <Check checked={draft.noSmoking} onChange={e=>update({noSmoking:e.target.checked})}>Prefer smoke-free journeys</Check>
    <Check checked={draft.switchMode} onChange={e=>update({switchMode:e.target.checked})}>Open to changing travel mode for a shared ride</Check>
   </>}
   {step===4&&<div className="review">
    <p><b>Role:</b> {roles[role]}</p>
    <p><b>Residential zone:</b> {network.zones.find(zone=>zone.id===draft.zone)?.name}</p>
    <p><b>Residential stop:</b> {pickups.find(stop=>String(stop.id)===draft.pickup)?.name||'No preference'}</p>
    <p><b>Campus point:</b> {campusPoints.find(stop=>String(stop.id)===draft.campus)?.name||'No preference'}</p>
    <p><b>Days:</b> {weekdays.filter((_,index)=>draft.days&(1<<index)).join(', ')}</p>
    <p><b>Arrival:</b> {draft.arrivalStart}–{draft.arrivalEnd} · <b>Departure:</b> {draft.departureStart}–{draft.departureEnd}</p>
    <p><b>Usual mode:</b> {modes[draft.mode as keyof typeof modes]}</p>
    {rides&&<p><b>Ride type:</b> {vehicleChoices[draft.pool as keyof typeof vehicleChoices]} · <b>Seats needed:</b> {seatsNeeded}</p>}
    {drives&&<p><b>Vehicle:</b> {draft.vehicle?modes[draft.vehicle as 'car'|'bike']:'None yet'} · <b>Carpool seats:</b> {seatsOffered} · <b>Detour:</b> {draft.detour?draft.detour+' km':'Set per offer'}</p>}
    <p>{draft.wait} min pickup wait · {draft.noSmoking?'Prefers smoke-free rides':'No smoke-free preference'} · {draft.switchMode?'Open to switching modes':'Usual travel mode preferred'}</p>
   </div>}
   <Feedback error={error||(step===4?action.error:undefined)}/>
   <div className="actions">
    {step>0&&<Button kind="secondary" type="button" disabled={action.pending} onClick={()=>{setError('');setStep(step-1)}}>Back</Button>}
    <Button type="submit" disabled={action.pending}>{step===4?'Complete setup':'Next'} <ArrowRight size={17}/></Button>
    {!action.pending&&<Button kind="quiet" asChild><Link to="/home">Finish later</Link></Button>}
   </div>
  </form>
  {addStop&&<AddPickupStop zones={network.zones} initialZone={draft.zone} close={()=>setAddStop(false)} onAdded={(id,zone)=>{
   if(zone===draft.zone)update({pickup:String(id)})
   setStopNotice('Pickup stop available in '+network.zones.find(option=>option.id===zone)?.name+'.')
   setAddStop(false)
  }}/>}
 </section>
}
