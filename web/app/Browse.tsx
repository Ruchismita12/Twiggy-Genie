import {useEffect,useState} from 'react';

type Dish={id:string;name:string;price:number;reason:string;allergens:string[];rating:number};
type Place={id:string;name:string;city:string;cuisine:string;rating:number;is_open:boolean;menu:Dish[]};
type Controls={busy:boolean;change:(id:string,n:number)=>void};
export function Step({id,name,count,busy,change,reason}:{id:string;name:string;count:number;reason?:string}&Controls){
 return <div className="stepper">{count>0&&<><button disabled={busy} aria-label={'Remove one '+name} onClick={()=>change(id,-1)}>−</button><b>{count}</b></>}
 <button disabled={busy||!!reason} aria-label={'Add '+name} onClick={()=>change(id,1)}>{count?'+':'Add +'}</button></div>
}
export function Browse({token,items,city,busy,change,checkout,total}:{token:string;items:{id:string;quantity:number}[];city:string;checkout:()=>void;total:number}&Controls){
 const [places,setPlaces]=useState<Place[]>([]),[query,setQuery]=useState(''),[filter,setFilter]=useState(city),[selected,setSelected]=useState(''),[failed,fail]=useState(false),[retry,setRetry]=useState(0);
 useEffect(()=>{
  const ctrl=new AbortController();
  fail(false);
  fetch('/api/catalog',{headers:{Authorization:'Bearer '+token},cache:'no-store',signal:ctrl.signal})
   .then(r=>{if(!r.ok)throw Error();return r.json()}).then(setPlaces).catch(()=>{if(!ctrl.signal.aborted)fail(true)});
  return ()=>ctrl.abort()
 },[token,retry]);
 const place=places.find(p=>p.id===selected);
 const matches=(s:string)=>s.toLowerCase().includes(query.trim().toLowerCase());
 const visible=places.filter(p=>(filter==='all'||filter===p.city)&&(matches(p.name+' '+p.cuisine)||p.menu.some(d=>matches(d.name))));
 const foodSearch=!!query.trim()&&visible.some(p=>p.menu.some(d=>matches(d.name)));
 const shown=foodSearch?visible.filter(p=>p.menu.some(d=>matches(d.name))):visible;
 const dishes=place?.menu.filter(d=>matches(d.name)).sort((a,b)=>Number(!!a.reason)-Number(!!b.reason));
 function open(id:string){setSelected(id);setQuery('');document.querySelector('.market')?.scrollTo(0,0)}
 return <section className="market"><div className="store">
 {place&&<button onClick={()=>open('')}>← All restaurants</button>}
 <p className="eyebrow">{place?place.city+' · '+place.cuisine:`Delivering in ${filter||city}`}</p>
 <h1>{place?.name||'Restaurants'}</h1>
 <div className="find"><input type="search" aria-label="Search" placeholder={place?'Search this menu':'Restaurants, dishes or cuisines'} value={query} onChange={e=>setQuery(e.target.value)}/>
 {!place&&<select aria-label="City" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">All cities</option>{Array.from(new Set([city,...places.map(p=>p.city)])).map(c=><option key={c}>{c}</option>)}</select>}</div>
 {failed?<button onClick={()=>setRetry(retry+1)}>Reload restaurants</button>:!places.length?<p>Loading restaurants…</p>:place?<><p>{dishes?.length} dishes · {place.is_open?'Open':'Closed'}{place.city!==city?' · Outside your delivery city':''}</p>
 <div className="menuRows">{dishes?.map(d=><article key={d.id}><div><b>{d.name}</b><small>₹{d.price} · ★ {d.rating}</small>{!!d.allergens.length&&<small>Contains {d.allergens.join(', ').replaceAll('_',' ')}</small>}{d.reason&&<small>{d.reason}</small>}</div>
 <Step {...d} count={items.find(i=>i.id===d.id)?.quantity||0} busy={busy} change={change}/></article>)}</div></>:<>
 <p>{shown.length} restaurants · Your delivery city appears first</p>
 <div className="places">{shown.map(p=><button key={p.id} onClick={()=>open(p.id)}>
 <span>{p.cuisine} <strong>{p.rating?'★ '+p.rating:p.menu.length+' dishes'}</strong></span>
 <b>{p.name}</b><small>{p.city} · {p.is_open?'Open':'Closed'} · {p.menu.length} dishes →</small></button>)}</div></>}
 {!!total&&<button className="primary checkout" onClick={checkout}>View cart · ₹{total} →</button>}
 </div></section>
}
