export const clock=(min:number)=>String(Math.floor(min/60)).padStart(2,'0')+':'+String(min%60).padStart(2,'0')
export const inputClock=(min:number)=>clock(min%1440)
export function minutes(value:string,end=false){const [h,m]=value.split(':').map(Number);const t=h*60+m;return end&&t===0?1440:t}
export const money=(paise:number)=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:2,minimumFractionDigits:0}).format(paise/100)
export const direction=(value:string)=>value==='outbound'?'From campus':'To campus'
export const mode=(value:string)=>value==='bike'?'Bikepool':'Carpool'
export const words=(value:string)=>value.replaceAll('_',' ')
export function bookingTab(state:string){
 if(state==='confirmed'||state==='boarded')return 'upcoming'
 if(state==='requested'||state==='accepted')return 'requests'
 return 'history'
}
export const initials=(name:string)=>name.trim().split(/\s+/).slice(0,2).map(ch=>ch[0]).join('').toUpperCase()
export const dateLabel=(value:string)=>new Intl.DateTimeFormat('en-IN',{dateStyle:'medium',timeZone:'Asia/Kolkata'}).format(new Date(value+'T08:00:00+05:30'))
export function nextDay(value:string){return new Date(new Date(value+'T00:00:00Z').getTime()+86_400_000).toISOString().slice(0,10)}
export const consentSummary=(status:string, allowed:boolean)=>allowed && ['confirmed','boarded'].includes(status)

