import {lazy,Suspense,useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {QueryClient,QueryClientProvider,useQueryClient} from '@tanstack/react-query'
import {BrowserRouter,Link,Navigate,Route,Routes,useLocation,useNavigate} from 'react-router-dom'
import {api,setCsrf,useMember,useNetwork,type Member} from './api'
import {Button,Empty,Feedback,Loading,Shell} from './components'
import {Landing,Policy} from './Public'
import './style.css'

const Admin=lazy(()=>import('./Analytics').then(m=>({default:m.AdminPage})))
const Impact=lazy(()=>import('./Analytics').then(m=>({default:m.Impact})))
const AuthPage=lazy(()=>import('./Auth').then(m=>({default:m.AuthPage})))
const Recover=lazy(()=>import('./Auth').then(m=>({default:m.Recover})))
const Home=lazy(()=>import('./Rides').then(m=>({default:m.Home})))
const Find=lazy(()=>import('./Rides').then(m=>({default:m.Find})))
const Offer=lazy(()=>import('./Rides').then(m=>({default:m.Offer})))
const TripsPage=lazy(()=>import('./Journeys').then(m=>({default:m.TripsPage})))
const Schedule=lazy(()=>import('./Journeys').then(m=>({default:m.Schedule})))
const Safety=lazy(()=>import('./Journeys').then(m=>({default:m.Safety})))
const Notifications=lazy(()=>import('./Journeys').then(m=>({default:m.Notifications})))
const LegacyMatches=lazy(()=>import('./Journeys').then(m=>({default:m.LegacyMatches})))
const Account=lazy(()=>import('./Account').then(m=>({default:m.Account})))
const Onboarding=lazy(()=>import('./Onboarding'))
const Vehicles=lazy(()=>import('./Account').then(m=>({default:m.Vehicles})))
const client=new QueryClient({defaultOptions:{queries:{retry:1,refetchOnWindowFocus:true}}})

function App(){
 const session=useMember()
 const member=session.data??null
 const network=useNetwork()
 const query=useQueryClient()
 const location=useLocation()
 const navigate=useNavigate()
 const [offline,setOffline]=useState(!navigator.onLine)
 const [error,setError]=useState('')
 useEffect(()=>{window.scrollTo(0,0);if(location.hash){requestAnimationFrame(()=>document.getElementById(location.hash.slice(1))?.scrollIntoView())}},[location.pathname,location.hash])
 useEffect(()=>{
   const expired=()=>{setCsrf('');query.clear();navigate('/signin',{replace:true})}
   const connectivity=()=>setOffline(!navigator.onLine)
   window.addEventListener('session-expired',expired)
   window.addEventListener('online',connectivity)
   window.addEventListener('offline',connectivity)
   return ()=>{window.removeEventListener('session-expired',expired);window.removeEventListener('online',connectivity);window.removeEventListener('offline',connectivity)}
 },[query,navigate])
 async function logout(){try{await api('/auth/logout','POST');setCsrf('');query.clear();navigate('/',{replace:true})}catch(e){setError((e as Error).message)}}
 const protectedPage=(role:Member['role'],element:React.ReactNode)=>{
   if(session.isPending)return <Loading/>
   if(session.isError)return <section className="wrap narrow"><Feedback error="Could not check your session."/><Button onClick={()=>session.refetch()}>Try again</Button></section>
   if(!member)return <Navigate to="/signin" replace/>
   if(member.role!==role)return <Navigate to={member.role==='admin'?'/admin':'/home'} replace/>
   return element
 }
 return <Shell member={member} demo={network.data?.demo} logout={logout}>
 {offline&&<div className="network-strip">You’re offline. Reconnect before changing a booking.</div>}
 {error&&<div className="wrap"><Feedback error={error}/></div>}
 <Suspense fallback={<Loading/>}><Routes>
 <Route path="/" element={<Landing/>}/><Route path="/signin" element={<AuthPage key="signin"/>}/><Route path="/register" element={<AuthPage key="register" register/>}/><Route path="/recover" element={<Recover/>}/><Route path="/privacy" element={<Policy/>}/><Route path="/terms" element={<Policy terms/>}/><Route path="/safety" element={<Safety/>}/>
 <Route path="/home" element={protectedPage('commuter',<Home/>)}/><Route path="/find" element={protectedPage('commuter',<Find key={location.key}/>)}/><Route path="/offer" element={protectedPage('commuter',<Offer/>)}/><Route path="/trips" element={protectedPage('commuter',<TripsPage key={location.key}/>)}/><Route path="/schedule" element={protectedPage('commuter',<Schedule/>)}/><Route path="/matches" element={protectedPage('commuter',<LegacyMatches/>)}/><Route path="/account" element={protectedPage('commuter',<Account/>)}/><Route path="/onboarding" element={protectedPage('commuter',<Onboarding/>)}/><Route path="/vehicles" element={protectedPage('commuter',<Vehicles/>)}/><Route path="/notifications" element={protectedPage('commuter',<Notifications/>)}/><Route path="/impact" element={protectedPage('commuter',<Impact/>)}/><Route path="/admin" element={protectedPage('admin',<Admin/>)}/>
 <Route path="*" element={<section className="wrap narrow"><Empty title="This page is unavailable"><Button asChild><Link to="/">Back home</Link></Button></Empty></section>}/></Routes></Suspense></Shell>
}
createRoot(document.getElementById('root')!).render(<QueryClientProvider client={client}><BrowserRouter><App/></BrowserRouter></QueryClientProvider>)
if(import.meta.env.PROD&&'serviceWorker' in navigator)window.addEventListener('load',()=>{void navigator.serviceWorker.register('/sw.js').catch(()=>{})})

