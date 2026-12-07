import type {ReactNode,ButtonHTMLAttributes} from 'react'
import {Slot} from '@radix-ui/react-slot'
import * as Dialog from '@radix-ui/react-dialog'
import {ArrowRight,BusFront,CalendarDays,CarFront,ChevronRight,CircleAlert,Home,MapPin,Menu,Plus,ShieldCheck,UserRound,X} from 'lucide-react'
import {Link,NavLink} from 'react-router-dom'
import type {Member} from './api'
import {initials} from './utils'

export function Button({className='',kind='primary',asChild,children,...rest}:ButtonHTMLAttributes<HTMLButtonElement>&{kind?:string;asChild?:boolean}){
  const Comp=asChild?Slot:'button'
  return <Comp className={'btn btn-'+kind+' '+className} {...rest}>{children}</Comp>
}
export function Brand(){return <Link to="/" className="brand" aria-label="BMSMiles home"><img src="/brand.svg" alt="" width="36" height="36"/><span>BMS<span>Miles</span><small>CAMPUS MOBILITY</small></span></Link>}
export function Field({label,children,help}:{label:string;children:ReactNode;help?:string}){return <label className="field"><span>{label}</span>{children}{help&&<small>{help}</small>}</label>}
export function Check({children,...props}:React.InputHTMLAttributes<HTMLInputElement>&{children:ReactNode}){return <label className="check"><input type="checkbox" {...props}/><span>{children}</span></label>}
export function Heading({eyebrow,title,description,action}:{eyebrow?:string;title:string;description?:string;action?:ReactNode}){return <header className="page-heading"><div>{eyebrow&&<div className="eyebrow">{eyebrow}</div>}<h1>{title}</h1>{description&&<p>{description}</p>}</div>{action}</header>}
export function Badge({children,tone='neutral'}:{children:ReactNode;tone?:string}){return <span className={'badge '+tone}>{children}</span>}
export function Feedback({error,message}:{error?:string;message?:string}){return <>{error&&<p className="feedback error" role="alert"><CircleAlert size={17}/>{error}</p>}{!error&&message&&<p className="feedback success" role="status">{message}</p>}</>}
export function Loading(){return <div className="loading" role="status" aria-label="Loading"><i/><i/><i/></div>}
export function Empty({title,children,icon='car'}:{title:string;children?:ReactNode;icon?:string}){return <div className="empty"><span className="icon-box">{icon==='pin'?<MapPin size={22}/>:icon==='shield'?<ShieldCheck size={22}/>:<CarFront size={23}/>}</span><h3>{title}</h3>{children}</div>}
export function Avatar({name}:{name:string}){return <span className="avatar" aria-hidden="true">{initials(name)||'BM'}</span>}
export function Modal({title,description,children,open,onOpenChange}:{title:string;description:string;children:ReactNode;open:boolean;onOpenChange:(open:boolean)=>void}){
  return <Dialog.Root open={open} onOpenChange={onOpenChange}><Dialog.Portal><Dialog.Overlay className="overlay"/><Dialog.Content className="modal"><div className="modal-title"><Dialog.Title>{title}</Dialog.Title><Dialog.Close className="icon-button" aria-label="Close"><X size={20}/></Dialog.Close></div><Dialog.Description className="muted">{description}</Dialog.Description>{children}</Dialog.Content></Dialog.Portal></Dialog.Root>
}
const mobile=[['/home','Home',Home],['/find','Find',MapPin],['/offer','Offer',Plus],['/trips','Trips',CalendarDays],['/account','Account',UserRound]] as const
export function Shell({member,demo,children,logout}:{member:Member|null;demo?:boolean;children:ReactNode;logout:()=>void}){
  return <><a className="skip" href="#main">Skip to content</a><header className="topbar"><div className="top-inner"><Brand/>
  <nav aria-label="Main navigation" className="top-nav">{member?.role==='commuter'?<>{mobile.slice(0,4).map(([to,label])=><NavLink key={to} to={to}>{label==='Find'?'Find a ride':label==='Offer'?'Offer a ride':label==='Trips'?'My trips':label}</NavLink>)}</>:member?.role==='admin'?<NavLink to="/admin">Transport dashboard</NavLink>:<><Link to="/#how">How it works</Link><Link to="/safety">Safety</Link></>}</nav>
  <div className="top-actions">{member?<>{member.role==='commuter'&&<Link className="icon-button account-shortcut" aria-label="Notifications" to="/notifications"><BusFront size={19}/></Link>}<details className="menu"><summary className="icon-button" aria-label="Account menu">{member.alias?<Avatar name={member.alias}/>:<Menu size={21}/>}</summary><div className="menu-panel">{member.role==='commuter'&&<><Link to="/account">Account settings</Link><Link to="/notifications">Notifications</Link><Link to="/impact">My impact</Link><Link to="/safety">Safety centre</Link></>}<button type="button" onClick={logout}>Sign out</button></div></details></>:<><Link className="sign-link" to="/signin">Sign in</Link><Button asChild><Link to="/register">Get started <ArrowRight size={16}/></Link></Button></>}</div></div></header>
  {demo&&<div className="demo-strip">Synthetic demonstration · use fictional account and vehicle details</div>}
  <main id="main">{children}</main>
  {member?.role==='commuter'&&<nav aria-label="Mobile navigation" className="bottom-nav">{mobile.map(([to,label,Icon])=><NavLink key={to} to={to}><Icon size={21}/><span>{label}</span></NavLink>)}</nav>}
  <footer className="site-footer"><Brand/><span>BMSIT&M · Bengaluru</span><nav aria-label="Footer"><Link to="/safety">Support</Link><Link to="/privacy">Privacy</Link><Link to="/terms">Terms</Link></nav></footer></>
}
export function LinkRow({to,title,detail,icon}:{to:string;title:string;detail:string;icon?:ReactNode}){return <Link to={to} className="link-row"><span className="icon-box">{icon||<ArrowRight size={19}/>}</span><span><strong>{title}</strong><small>{detail}</small></span><ChevronRight size={18}/></Link>}

