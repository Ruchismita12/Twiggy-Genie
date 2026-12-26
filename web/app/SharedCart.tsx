'use client';
import ThemeToggle from './ThemeToggle';
import {useEffect,useState} from 'react';

type Dish={id:string;name:string;price:number;restaurant_name:string;veg_type:string;allergens:string[];quantity:number;previously_ordered:boolean};
type Restaurant={id:string;name:string;cuisine:string;rating:number};
type Shared={menu:Dish[];items:Dish[];total:number;city:string;restaurants?:Restaurant[]};
type Suggestions={items:Dish[];label:string;weather:null|{temperature_2m:number;precipitation:number}};

export function GuestCart({link}:{link:string}){
  const [data,setData]=useState<Shared|null>(null);
  const [error,setError]=useState(''),[query,setQuery]=useState(''),[busy,setBusy]=useState(false),[restaurant,setRestaurant]=useState('');
  async function load(dish_id?:string,restaurant_id=restaurant,remove_dish_id?:string,set_dish_quantity?:number){
    setBusy(true);setError('');
    if(dish_id&&set_dish_quantity!==undefined&&data){
      const line=data.items.find(i=>i.id===dish_id);
      if(line){
        const next=data.items.map(i=>i.id===dish_id?{...i,quantity:set_dish_quantity}:i).filter(i=>i.quantity>0);
        setData({...data,items:next,total:data.total+(set_dish_quantity-line.quantity)*line.price});
      }
    }
    try{
      const response=await fetch('/api/group/cart',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({link,query,dish_id:remove_dish_id?undefined:dish_id,remove_dish_id,set_dish_quantity,restaurant_id:restaurant_id||undefined})});
      const result=await response.json();
      if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'This link is unavailable.');
      setData(result);
    }catch(e){setError(e instanceof Error?e.message:'Unable to load cart.')}
    finally{setBusy(false)}
  }
  useEffect(()=>{void load()},[link]);
  return <main className="guestPage"><section><ThemeToggle/>
    <div className="brand">✦ twiggy genie</div>
    <h1>Group order {data?'· '+data.city:''}</h1>
    <p>Choose food for the shared cart. Only the host can check out. Check the listed allergens before adding.</p>
    {error&&<p className="error" role="alert">{error}</p>}
    {data&&<>
      <div className="groupSummary" aria-live="polite"><b>Shared cart · ₹{data.total}</b>
        {data.items.map(d=><div key={d.id}>{d.quantity} × {d.name} · {d.restaurant_name}</div>)}
      </div>
      <form onSubmit={e=>{e.preventDefault();void load()}}>
        <select aria-label="Restaurant" value={restaurant} onChange={e=>{setRestaurant(e.target.value);void load(undefined,e.target.value)}}>
          <option value="">All restaurants in {data.city}</option>
          {(data.restaurants||[]).map(r=><option value={r.id} key={r.id}>{r.name} · {r.cuisine}</option>)}
        </select>
        <input aria-label="Search dishes" placeholder="Search dishes" value={query} onChange={e=>setQuery(e.target.value)}/>
        <button className="primary" disabled={busy}>Search</button>
      </form>
      {!data.menu.length&&<p>No matching dishes within the remaining budget.</p>}
      {data.menu.map(d=><div className="guestDish" key={d.id}><div><b>{d.name} · ₹{d.price}</b>
        <small>{d.restaurant_name} · {d.veg_type}</small>
        <small>Allergens listed: {d.allergens.join(', ')||'none listed'}</small></div>
        <div className="stepper">{(data.items.find(i=>i.id===d.id)?.quantity||0)>0&&<><button type="button" aria-label={'Remove one '+d.name} disabled={busy} onClick={()=>load(d.id,restaurant,undefined,Math.max(0,(data.items.find(i=>i.id===d.id)?.quantity||0)-1))}>−</button><b>{data.items.find(i=>i.id===d.id)?.quantity}</b></>}<button type="button" aria-label={'Add one '+d.name} disabled={busy} onClick={()=>load(d.id)}>+</button></div></div>)}
    </>}
    <a href="/">Open my own Genie</a>
  </section></main>
}

export function CartActions({token,expires,busy,send}:{token:string;expires?:number;busy:boolean;send:(text:string,dishId?:string)=>void}){
  const [link,setLink]=useState(''),[open,setOpen]=useState(Boolean(expires&&expires>Date.now()/1000));
  const [status,setStatus]=useState(''),[loading,setLoading]=useState(false);
  const [picks,setPicks]=useState<Suggestions|null>(null);
  const [weather,setWeather]=useState(false);
  async function action(kind:'create'|'close'|'suggestions'){
    setLoading(true);setStatus('');
    try{
      const suggest=kind==='suggestions';
      const response=await fetch(suggest?'/api/suggestions?weather='+weather:'/api/group/'+kind,
        {method:suggest?'GET':'POST',cache:'no-store',headers:{Authorization:'Bearer '+token}});
      if(!response.ok)throw Error();
      const result=await response.json();
      if(suggest){
        setPicks(result);
        if(weather&&!result.weather)setStatus('Weather unavailable. Showing mealtime picks.');
      }else{
        setOpen(kind==='create');
        setLink(result.link?location.origin+'/#group='+result.link:'');
        setStatus(kind==='create'?'Guests can add items for one hour. Switching chats closes this link.':'Link closed.');
      }
    }catch{setStatus('Could not complete this action. Please try again.')}
    finally{setLoading(false)}
  }
  return <div className="cartExtras">
    <details><summary>Group order</summary>
      <p>Anyone with the link can see the cart and add dishes. Only you can confirm.</p>
      <button disabled={busy||loading} onClick={()=>action('create')}>{open?'Replace link':'Create group link'}</button>
      {link&&<><input aria-label="Guest link" readOnly value={link} onFocus={e=>e.target.select()}/>
        <button onClick={async()=>{try{await navigator.clipboard.writeText(link);setStatus('Link copied.')}catch{setStatus('Select the link and copy it manually.')}}}>Copy link</button></>}
      {open&&<button disabled={loading} onClick={()=>action('close')}>Close link</button>}
    </details>
    <details><summary>Suggestions for you</summary>
      <label><input type="checkbox" checked={weather} onChange={e=>setWeather(e.target.checked)}/> Use city weather</label>
      <button disabled={loading||busy} onClick={()=>action('suggestions')}>Find suggestions</button>
      {picks&&<><b>{picks.weather?'Recommended for you':picks.label}</b>
        {!picks.items.length&&<p>No matches within your remaining budget.</p>}
        {picks.items.map(d=><button className="pick" key={d.id} disabled={busy} onClick={()=>send('Add 1 × '+d.name+' from '+d.restaurant_name+' to my cart',d.id)}>
          {d.name} · ₹{d.price}<small>{d.restaurant_name}{d.previously_ordered?' · Ordered before':''}</small>
        </button>)}</>}
    </details>
    {status&&<small role="status">{status}</small>}
  </div>
}
