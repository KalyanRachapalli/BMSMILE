import {useState} from 'react'
import {ArrowRight,Eye,EyeOff,GraduationCap} from 'lucide-react'
import {Link,Navigate,useNavigate} from 'react-router-dom'
import {useQueryClient} from '@tanstack/react-query'
import {useForm} from 'react-hook-form'
import {zodResolver} from '@hookform/resolvers/zod'
import {z} from 'zod'
import {api,setCsrf,useAction,useMember,useNetwork,type Member} from './api'
import {Badge,Button,Feedback,Field,Heading,Check} from './components'

const authSchema=z.object({email:z.email('Enter a complete college email address.'),password:z.string().min(1,'Enter your password.'),confirm:z.string(),consent:z.boolean(),phone:z.string().optional()})
type AuthValues=z.infer<typeof authSchema>
export function AuthPage({register=false}:{register?:boolean}){
  const member=useMember().data
  const network=useNetwork().data
  const navigate=useNavigate()
  const client=useQueryClient()
  const [visible,setVisible]=useState(false)
  const [error,setError]=useState('')
  const form=useForm<AuthValues>({resolver:zodResolver(authSchema),defaultValues:{email:'',password:'',confirm:'',consent:false,phone:''}})
  const next=new URLSearchParams(location.search).get('next')
  const destination=(account:Member)=>{
    if(account.role==='admin')return '/admin'
    if(!account.commute_configured)return '/onboarding'
    return next&&['/find','/offer'].includes(next)?next:'/home'
  }
  if(member)return <Navigate to={destination(member)} replace/>
  async function submit(values:AuthValues){
    setError('')
    const phone=values.phone?.replace(/[\s().-]/g,'')||''
    if(register&&(values.password.length<10||values.password!==values.confirm||!values.consent||!/^\+[1-9][0-9]{7,14}$/.test(phone))){
      setError(values.password.length<10?'Choose at least 10 characters.':values.password!==values.confirm?'Your passwords do not match.':!/^\+[1-9][0-9]{7,14}$/.test(phone)?'Enter a phone number with country code, such as +919876543210.':'Accept the privacy notice to create an account.');return
    }
    try{
      const result=await api<Member>(register?'/auth/register':'/auth/login','POST',{email:values.email,password:values.password,...register&&{consent:values.consent,phone:values.phone}})
      client.removeQueries({predicate:q=>q.queryKey[0]!=='session'})
      setCsrf(result.csrf);client.setQueryData(['session'],result)
      navigate(destination(result),{replace:true})
    }catch(problem){setError((problem as Error).message);form.setValue('password','');form.setValue('confirm','')}
  }
  return <section className="auth-layout wrap"><aside className="auth-feature"><GraduationCap size={37}/><Badge>FOR BMSIT&amp;M</Badge><h2>Go further<br/>together.</h2><p>Share a ride with people from your campus community.</p><div className="auth-orbit"/></aside>
  <div className="auth-form"><Heading eyebrow="BMSMILES" title={register?'Create an account':'Welcome back'} description={register?'Use your college email to get started.':'Sign in to plan your campus commute.'}/>
  <form onSubmit={form.handleSubmit(submit)} className="form-stack">
    <Field label="College email" help={form.formState.errors.email?.message}><input {...form.register('email')} autoComplete="email" placeholder={'you@'+(network?.domain||'bmsit.in')}/></Field>
    <Field label="Password" help={form.formState.errors.password?.message}><span className="password-field"><input {...form.register('password')} type={visible?'text':'password'} autoComplete={register?'new-password':'current-password'} maxLength={72}/><button type="button" className="icon-button" aria-label={visible?'Hide password':'Show password'} onClick={()=>setVisible(!visible)}>{visible?<EyeOff size={18}/>:<Eye size={18}/>}</button></span></Field>
    {register&&<Field label="Phone number" help="Use international format with country code, for example +919876543210. No OTP or SMS will be sent."><input {...form.register('phone')} type="tel" inputMode="tel" autoComplete="tel" placeholder="+919876543210" maxLength={32} required aria-invalid={Boolean(error&&!form.getValues('phone'))}/></Field>}
    {register?<><Field label="Confirm password"><input {...form.register('confirm')} type={visible?'text':'password'} autoComplete="new-password" maxLength={72}/></Field><Check {...form.register('consent')}>I agree to the privacy notice and terms.</Check></>:<Link to="/recover" className="text-link">Forgot password?</Link>}
    <Feedback error={error}/><Button type="submit" disabled={form.formState.isSubmitting}>{form.formState.isSubmitting?'Please wait…':register?'Create account':'Sign in'}<ArrowRight size={17}/></Button>
  </form><p className="auth-alternate">{register?'Already registered?':'New to BMSMiles?'} <Link to={register?'/signin':'/register'}>{register?'Sign in':'Create an account'}</Link></p></div></section>
}

export function Recover(){
  const net=useNetwork().data
  const action=useAction()
  const [email,setEmail]=useState('')
  return <section className="wrap narrow"><Heading title="Recover your account" description="Use the college email already verified on your account."/>
  {net?.smtp?<div className="panel form-stack"><Field label="College email"><input value={email} onChange={e=>setEmail(e.target.value)} type="email"/></Field><Button kind="secondary" disabled={action.pending||!email} onClick={()=>action.run('/auth/recovery',{email},'POST','If eligible, check your inbox for a code.')}>Request recovery code</Button><form className="form-stack" onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);void action.run('/auth/reset',{email,code:f.get('code'),password:f.get('password')},'POST','Password changed. You can sign in again.')}}><Field label="Six-digit code"><input name="code" inputMode="numeric" pattern="[0-9]{6}" required/></Field><Field label="New password"><input name="password" type="password" minLength={10} maxLength={72} required/></Field><Button disabled={action.pending||!email}>Reset password</Button></form><Feedback {...action}/></div>:<div className="panel"><p>Email recovery is unavailable on this installation. Contact the campus mobility administrator.</p><Link to="/signin" className="text-link">Back to sign in</Link></div>}</section>
}

