import {ArrowRight,Bike,CalendarDays,CarFront,MapPin,ShieldCheck} from 'lucide-react'
import {motion,useReducedMotion} from 'motion/react'
import {Link} from 'react-router-dom'
import {useMember} from './api'
import {Button,Heading} from './components'

function RouteIllustration(){
  return <div className="illustration" aria-label="Illustrative diagram of neighbourhoods converging on the BMSIT&M campus">
    <svg viewBox="0 0 620 500" role="img" aria-label="Illustrative campus connections">
      <defs><pattern id="grid" width="30" height="30" patternUnits="userSpaceOnUse"><path d="M30 0H0V30" fill="none" stroke="#dce5ee" strokeWidth="1"/></pattern></defs>
      <rect width="620" height="500" fill="url(#grid)"/>
      <path d="M390 0L366 79L430 122L435 176L405 229L469 289L468 337L535 365L528 434L604 463" fill="none" stroke="#dbe8ec" strokeWidth="24"/>
      <path d="M-20 160H142L202 191H234M0 336H145L229 291M618 87H534L471 160H414M500 500L423 406H382L330 332" fill="none" stroke="#e3e9f0" strokeWidth="7"/>
      <circle cx="297" cy="238" r="126" fill="#e6edf4" opacity=".7"/><circle cx="297" cy="238" r="96" fill="none" stroke="#c4d2df" strokeDasharray="5 7"/>
      <path d="M104 365H155Q176 365 187 346L242 265Q258 238 282 238H297" fill="none" stroke="#c62828" strokeWidth="6" strokeLinecap="round"/><path d="M116 119H162Q192 119 209 144L259 215Q276 238 297 238" fill="none" stroke="#32567c" strokeDasharray="7 10" strokeWidth="4" strokeLinecap="round"/><path d="M488 155H442Q415 155 397 177L350 222Q333 238 297 238" fill="none" stroke="#5d849c" strokeDasharray="7 10" strokeWidth="4" strokeLinecap="round"/><path d="M457 365H403Q382 365 365 338L319 265" fill="none" stroke="#7c9b8e" strokeDasharray="7 10" strokeWidth="4" strokeLinecap="round"/>
      <g fill="white" strokeWidth="3"><circle cx="104" cy="365" r="8" stroke="#c62828"/><circle cx="116" cy="119" r="7" stroke="#32567c"/><circle cx="488" cy="155" r="7" stroke="#5d849c"/><circle cx="457" cy="365" r="7" stroke="#7c9b8e"/></g>
      <text x="86" y="398">Hebbal</text><text x="65" y="95">North corridor</text><text x="458" y="129">East corridor</text><text x="400" y="399">West corridor</text>
      <rect x="262" y="203" width="70" height="70" rx="21" fill="#10233f"/><path d="M281 234l16-8 16 8-16 8zM285 237v9q12 9 24 0v-9" fill="none" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
      <text x="297" y="303" textAnchor="middle" className="map-campus-name">BMSIT&amp;M</text>
    </svg>
    <div className="figure-label"><span className="icon-box"><MapPin size={20}/></span><div><b>Campus commute network</b><small>Illustrative connections</small></div></div>
  </div>
}

export function Landing(){
  const member=useMember().data
  const reduced=useReducedMotion()
  const page=(target:string)=>member?.role==='admin'?'/admin':member?target:'/signin?next='+target
  return <><section className="hero wrap">
    <motion.div className="hero-text" initial={reduced?false:{opacity:0,y:12}} animate={{opacity:1,y:0}} transition={{duration:.28}}>
      <div className="eyebrow"><span className="status-dot"/> CAMPUS-EXCLUSIVE RIDE SHARING</div>
      <h1>Your campus.<br/>Your community.<br/><em>Your ride.</em></h1>
      <p>Find or share a commute with BMSIT&amp;M students, faculty and staff. Pick a campus stop, choose your schedule, and share the journey.</p>
      <div className="actions"><Button asChild><Link to={page('/find')}>Find a ride <ArrowRight size={18}/></Link></Button><Button kind="secondary" asChild><Link to={page('/offer')}>Offer a ride</Link></Button></div>
      <div className="trust-line"><ShieldCheck size={17}/> College email required to register</div>
    </motion.div><RouteIllustration/>
  </section><section className="travel-types"><div className="wrap type-grid">
    <div><span className="icon-box"><CarFront size={24}/></span><div><h2>Carpool</h2><p>Share available seats and see the estimated contribution before requesting.</p></div></div>
    <div><span className="icon-box"><Bike size={24}/></span><div><h2>Bikepool</h2><p>One passenger per ride. Both people confirm helmet availability.</p></div></div>
    <div><span className="icon-box"><CalendarDays size={23}/></span><div><h2>Daily or one-time</h2><p>Plan a single campus ride or fit a regular commute into your week.</p></div></div>
  </div></section>
  <section id="how" className="wrap editorial-section"><Heading eyebrow="HOW IT WORKS" title="Three steps to a shared commute"/><div className="step-grid">{[['Create your account','Register with your college email and phone number. No OTP or SMS is sent.'],['Choose your commute','Search approved places by date and time, or publish an offer.'],['Connect after acceptance','When the driver accepts a ride request, both participants can see each other’s phone number.']].map(([label,desc],i)=><article key={label}><span>0{i+1}</span><h3>{label}</h3><p>{desc}</p></article>)}</div></section>
  <section className="wrap editorial-section faq"><Heading title="Good to know"/><div>{[['Who can book?','Commuters using a BMSIT&M college email address and a completed commute profile.'],['When are phone numbers shared?','The driver and rider can see each other’s phone number after the driver accepts the ride request. BMSMiles does not send an OTP or SMS.'],['When is email shared?','Both participants must opt in before the app shares college email addresses for a confirmed booking.'],['Does BMSMiles collect payments?','The site shows an estimated share of commute costs. It does not transfer money.'],['Are the map routes live?','The map shows campus points and illustrative corridors. Live traffic and ETAs are unavailable.']].map(([q,a])=><details key={q}><summary>{q}</summary><p>{a}</p></details>)}</div></section></>
}

export function Policy({terms=false}:{terms?:boolean}){return <section className="wrap narrow editorial-section"><Heading title={terms?'Terms of use':'Privacy by design'}/><article className="panel reading">{terms?<><h2>Campus travel only</h2><p>Use this platform for journeys to or from approved BMSIT&amp;M points. Keep your account and vehicle details accurate. Confirm all arrangements before travelling.</p><h2>Community conduct</h2><p>Respect your fellow commuters. Use the reporting controls in a booking if a safety issue arises. The site does not dispatch emergency services.</p></>:<><h2>What BMSMiles stores</h2><p>College email, a password hash, phone number, commute preferences, booking and consent status, and any submitted impact reports. Phone numbers are stored in the account database without application-level encryption. Use an alias and a residential zone. Exact home addresses and live GPS are unnecessary.</p><h2>Contact visibility</h2><p>After a driver accepts a ride request, each participant can see the other participant’s phone number in the booking. No OTP or SMS is sent. College email remains hidden until both participants consent on a confirmed booking. A person may have already copied a number they saw.</p><h2>Account controls</h2><p>Open Account to change your password, deactivate, or permanently delete your profile and account data.</p></>}</article></section>}

