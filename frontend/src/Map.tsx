import {useEffect,useRef,useState} from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type {Network} from './api'

const colors=['#c62828','#2b6584','#6e719a','#27806a']
const pin=(campus=false)=>L.divIcon({className:'map-marker-wrap',html:campus?'<span class="campus-marker">B</span>':'<span class="map-marker"></span>',iconSize:campus?[36,36]:[16,16],iconAnchor:campus?[18,18]:[8,8]})
const safe=(label:string)=>{const node=document.createElement('span');node.textContent=label;return node}
export default function Map({network,stopId,campusId,counts}:{network:Network;stopId?:number;campusId?:number;counts?:Record<string,number>}){
  const el=useRef<HTMLDivElement>(null)
  const map=useRef<L.Map|null>(null)
  const [baseUnavailable,setBaseUnavailable]=useState(false)
  useEffect(()=>{
    if(!el.current)return
    const center:L.LatLngTuple=[network.campus.lat,network.campus.lon]
    const m=L.map(el.current,{scrollWheelZoom:false,zoomControl:false}).setView(center,12)
    map.current=m
    L.control.zoom({position:'bottomright'}).addTo(m)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'})
      .on('tileerror',()=>setBaseUnavailable(true)).on('tileload',()=>setBaseUnavailable(false)).addTo(m)
    const observer=new ResizeObserver(()=>m.invalidateSize())
    observer.observe(el.current)
    return ()=>{observer.disconnect();m.remove();map.current=null}
  },[network.campus.lat,network.campus.lon])
  useEffect(()=>{
    const m=map.current
    if(!m)return
    const layers=L.layerGroup().addTo(m)
    const campus:L.LatLngTuple=[network.campus.lat,network.campus.lon]
    const pick=network.stops.find(s=>s.id===stopId)
    const destination=network.stops.find(s=>s.id===campusId)
    const from=pick?.lat!=null&&pick.lon!=null?[pick.lat,pick.lon] as L.LatLngTuple:null
    const to=destination?.lat!=null&&destination.lon!=null?[destination.lat,destination.lon] as L.LatLngTuple:null
    for(const [index,corridor] of network.corridors.entries()){
      const points=corridor.zone_ids.flatMap(id=>network.zones.filter(z=>z.id===id).map(z=>[z.lat,z.lon] as L.LatLngTuple))
      L.polyline([...points,campus],{color:colors[index%colors.length],weight:3,opacity:.76,dashArray:'6 9'}).bindTooltip(safe(corridor.name+' corridor · illustrative')).addTo(layers)
    }
    for(const z of network.zones){
      const count=counts?.[z.id]
      L.circleMarker([z.lat,z.lon],{radius:count===undefined?5:8+Math.sqrt(count)*2,color:'#285369',fillColor:count===undefined?'#fff':'#f18a63',fillOpacity:.65,weight:2}).bindTooltip(safe(z.name+(count===undefined?'':' · approx. '+count+' commuters')),{permanent:baseUnavailable&&['hebbal','jakkur','kogilu','yelahanka_new_town','doddaballapur_road'].includes(z.id),direction:'right'}).addTo(layers)
    }
    L.marker(campus,{icon:pin(true)}).bindTooltip(safe(network.campus.name+' · approximate')).addTo(layers)
    for(const s of network.stops.filter(stop=>stop.lat!=null&&stop.lon!=null)){
      L.marker([s.lat!,s.lon!],{icon:pin()}).bindTooltip(safe(s.name)).addTo(layers)
    }
    if(from&&to){L.polyline([from,to],{color:'#c62828',weight:5,dashArray:'5 9'}).bindTooltip(safe('Illustrative connection')).addTo(layers);m.fitBounds(L.latLngBounds([from,to]),{padding:[48,48],maxZoom:14})}
    else if(from)m.setView(from,13)
    return ()=>{layers.remove()}
  },[network,stopId,campusId,counts,baseUnavailable])
  return <div className="map-shell"><div ref={el} className="commute-map" aria-label="Interactive campus commute map"/><div className="map-label"><b>BMSIT&M commute network</b><small>{baseUnavailable?'Street tiles unavailable · schematic view':'Illustrative corridors'}</small></div><button className="map-recenter" onClick={()=>map.current?.setView([network.campus.lat,network.campus.lon],12)}>Recenter map</button></div>
}

