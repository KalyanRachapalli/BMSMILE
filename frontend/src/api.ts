import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {useState} from 'react'

export interface Member { role:'commuter'|'admin'; alias:string|null; eligible:boolean; campus_verified:boolean; commute_configured:boolean; college_email:string; roster:boolean; identity:boolean; identity_id:string|null; category:string|null; email_verified:boolean; demo_verified:boolean; adult:boolean; moderator:boolean; csrf:string }
export interface Point {id:number;name:string;zone_id:string|null;lat:number|null;lon:number|null;zone_name?:string;active?:number;community_added?:number}
export interface Zone {id:string;name:string;lat:number;lon:number;adjacent:string[]}
export interface Network {zones:Zone[]; campus:{name:string;area:string;lat:number;lon:number}; corridors:{id:string;name:string;zone_ids:string[]}[];stops:Point[];today:string;domain:string;demo:boolean;demo_codes:boolean;real_enabled:boolean;smtp:boolean;settlement:boolean;safety_contacts:{india_emergency_phone:string;campus_security_phone:string|null;transport_office_email:string|null}}
export interface Profile {alias:string; campus_role:'student'|'staff';zone_id:string;arrival_start:number;arrival_end:number;departure_start:number;departure_end:number;current_mode:string;vehicle_type:string|null;fuel_type:string|null;mileage_km_per_litre:number|null;seats_offered:number;seats_needed:number;willing_to_switch:boolean}
export interface Preferences {role:string;weekdays:number;vehicle_kind:string|null;wait_minutes:number;no_smoking:boolean;preferred_stop_id:number|null;preferred_campus_id:number|null}
export interface Search {day:string;direction:string;stop_id:number;campus_id:number|null;start:number;end:number;vehicle_kind:string|null;helmets:boolean;minimum_seats:number;maximum_paise:number|null;sort:string;page:number}
export interface Match {id:number;alias:string;kind:string;zone:string;pickup:string;campus:string;stop_id:number;campus_id:number;day:string;direction:string;start:number;end:number;available:number;score:number;overlap:number;fare:number;high:number;distance:number}
export interface Vehicle {id:number;model:string;kind:string;colour:string;passenger_capacity:number;vehicle_review_until:string|null;licence_review_until:string|null;active:number}
export interface Ride {id:number;day:string;direction:string;start_min:number;end_min:number;status:string;reconfirm:number;stop_name:string;campus_name:string;seats:number;model:string;stop_id:number;stop_ids?:number[];has_boarded?:boolean;campus_id:number;vehicle_id:number;helmets:number}
export interface Booking {id:number;trip_id:number;state:string;day:string;direction:string;trip_start:number;trip_end:number;reconfirm:number;kind:string;model:string|null;colour:string|null;stop_name:string|null;pickup_sequence:number;pickup_stop_count:number;campus_name:string;peer_alias:string;fare_paise:number|null;as_driver:boolean;consented:boolean;phone_consented:boolean;reason:string|null;confirm_by:number|null}
let csrf = ''
export function setCsrf(value:string){ csrf=value }
export async function api<T>(path:string, method='GET', data?:unknown):Promise<T> {
  const response=await fetch('/api/v1'+path,{method,credentials:'same-origin',headers:{
    ...(data===undefined?{}:{'Content-Type':'application/json'}),
    ...(csrf?{'X-CSRF-Token':csrf}:{})
  },body:data===undefined?undefined:JSON.stringify(data)})
  if(!response.ok){
    if(response.status===401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event('session-expired'))
    const body=await response.json().catch(()=>({detail:'The service is unavailable. Try again.'}))
    throw new Error(typeof body.detail==='string'?body.detail:'Review the form and try again.')
  }
  return response.json()
}
export const useNetwork=()=>useQuery({queryKey:['network'],queryFn:()=>api<Network>('/network'),staleTime:60_000})
export const useMember=()=>useQuery({queryKey:['session'],queryFn:async()=>{const m=await api<Member|null>('/auth/session');setCsrf(m?.csrf||'');return m},retry:false,staleTime:30_000})
export const useProfile=()=>useQuery({queryKey:['profile'],queryFn:()=>api<{profile:Profile|null;preferences:Preferences|null}>('/profile')})
export const useVehicles=()=>useQuery({queryKey:['vehicles'],queryFn:()=>api<Vehicle[]>('/vehicles')})
export const useTrips=(page=0)=>useQuery({queryKey:['trips',page],queryFn:()=>api<{rides:Ride[];bookings:Booking[]}>('/trips?page='+page)})
export function useAction(){
  const client=useQueryClient()
  const [message,notice]=useState('')
  const mutation=useMutation({mutationFn:(args:{path:string;method:string;body?:unknown})=>api(args.path,args.method,args.body)})
  async function run<T>(path:string,body?:unknown,method='POST', message='Changes saved.'):Promise<T|undefined>{
    notice('')
    try{
      const value=await mutation.mutateAsync({path,method,body})
      notice(message)
      await client.invalidateQueries({predicate:q=>q.queryKey[0]!=='contact'})
      return value as T
    }catch{return undefined}
  }
  return {run,message,error:mutation.error?.message,pending:mutation.isPending}
}

