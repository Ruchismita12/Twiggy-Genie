'use client';
import {Browse,Step} from './Browse';
import ThemeToggle from './ThemeToggle';
import {GuestCart,CartActions} from './SharedCart';
import {useEffect,useRef,useState} from 'react';
type Item={id:string;name:string;restaurant_name:string;quantity:number;line_total:number;eta_minutes:number;allergens:string[]};
type Cart={version?:number;items:Item[];total:number;eta_minutes:number;budget:number};
type Order={order_id:string;status:string;total:number;items:Item[]};
type Message={role:'user'|'genie';text:string;tools:string[]};
type Profile={city:string;diet:string;allergens:string[];address:string;budget:number;lat?:number;lng?:number};
const blank:Profile={city:'Mumbai',diet:'veg',allergens:[],address:'',budget:500};
const starter:Message={role:'genie',text:'Hi! I’m Genie, your food-ordering assistant. Tell me what you’re craving, your budget, or how quickly you need it. I’ll handle the rest — and always ask before placing an order.',tools:[]};
const ideas=[['🌶️','Something spicy','Something spicy under ₹300 in 30 minutes'],['🥗','Light & healthy','A light vegetarian lunch'],['🍜','Dinner plans','Chinese food under ₹350'],['🍨','Sweet treat','A dessert under ₹150']];
function orderCount(order:Order){
  const count=order.items.reduce((sum,item)=>sum+item.quantity,0);
  return count+' '+(count===1?'item':'items');
}

function OrderContents({order}:{order:Order}){
  return <>
    <div className="orderTotal"><b>{orderCount(order)}</b><strong>&#8377;{order.total}</strong></div>
    <small>{order.order_id}</small>
    <ul className="orderLines">
      {order.items.map(item=><li key={item.id}>
        <span>{item.quantity} &times; {item.name}<small>{item.restaurant_name}</small></span>
        <span>&#8377;{item.line_total}</span>
      </li>)}
    </ul>
  </>;
}

export default function Home(){
  const [invite,setInvite]=useState<string|null>(null);
  useEffect(()=>{
    function readLink(){setInvite(new URLSearchParams(location.hash.slice(1)).get('group')||'')}
    readLink();
    window.addEventListener('hashchange',readLink);
    return ()=>window.removeEventListener('hashchange',readLink);
  },[]);
  if(invite===null)return <main aria-busy="true">Opening Genie&hellip;</main>;
  return invite?<GuestCart link={invite}/>:<Workspace/>;
}
function Workspace(){
const [expires,setExpires]=useState<number>();


const [token,setToken]=useState(''),[profile,setProfile]=useState<Profile>(blank),[messages,setMessages]=useState<Message[]>([starter]),[text,setText]=useState(''),[cart,setCart]=useState<Cart>({items:[],total:0,eta_minutes:0,budget:500}),[orders,setOrders]=useState<Order[]>([]),[busy,setBusy]=useState(false),[error,setError]=useState(''),[mode,setMode]=useState('signup'),[email,setEmail]=useState(''),[password,setPassword]=useState(''),[edit,setEdit]=useState(false),[voice,setVoice]=useState(false),[pending,setPending]=useState(false);
type Thread={id:string;title:string};
type Snapshot={invite_expires?:number;conversations:Thread[];active_id:string;messages:Message[];profile:Profile;email?:string;pending:boolean;cart:Cart};
const [threads,setThreads]=useState<Thread[]>([]);
const [active,setActive]=useState('');
const revision=useRef(0);
const [tab,setTab]=useState(0);
async function change(id:string,delta:number){
 if(busy)return;
 setBusy(true);setError('');revision.current++;
 try{setCart(await api('cart/step',{dish_id:id,delta,version:cart.version,conversation_id:active}));setPending(false)}
 catch(e){setError(String(e));await refresh()}
 finally{setBusy(false)}
}
function review(){setTab(0);send('Review cart')}
const tabs=['Twiggy Genie','Restaurants','Cart','Orders','Profile'];
const icons=['M12 2L15 9L22 12L15 15L12 22L9 15L2 12L9 9Z','M3 10L5 3H19L21 10Q18 14 15 10Q12 14 9 10Q6 14 3 10M5 12V21H19V12M10 21V16H14V21','M2 3H5L8 16H19L22 7H6M10 20a1 1 0 1 1-2 0a1 1 0 1 1 2 0M20 20a1 1 0 1 1-2 0a1 1 0 1 1 2 0','M5 3H19V22L15 19L12 22L9 19L5 22ZM9 8H15M9 13H15','M16 7a4 4 0 1 1-8 0a4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0Z'];

function showChat(data:Snapshot){
  revision.current++;
  if(data.email){setEmail(data.email);sessionStorage.setItem('twiggy-email',data.email)}
  setExpires(data.invite_expires);setThreads(data.conversations);setActive(data.active_id);
  setProfile(data.profile);setCart(data.cart);
  setMessages([starter,...data.messages]);setPending(data.pending);
  setText('');setError('');
}
const end=useRef<HTMLDivElement>(null);
async function api(path:string,body?:unknown,method='POST',tk=token){
  const unavailable='Genie is temporarily unavailable. Please try again in a moment.';
  let response:Response;
  try{
    response=await fetch('/api/'+path,{
      method:body===undefined?'GET':method,
      headers:{'Content-Type':'application/json',...(tk?{Authorization:'Bearer '+tk}:{})},
      ...(body===undefined?{}:{body:JSON.stringify(body)})
    });
  }catch{throw new Error(unavailable)}
  if(response.status>=500)throw new Error(unavailable);
  const data=await response.json().catch(()=>null);
  if(!data)throw new Error(unavailable);
  if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Please check your details and try again.');
  return data;
}
const refresh=async(t=token)=>{
  const current=revision.current;
  try{
    const data=await api('workspace',undefined,'GET',t);
    if(current!==revision.current)return;
    setCart(data.cart);setOrders(data.orders);
    if(!data.pending)setPending(false);
  }catch{/* Retain the last snapshot until the next poll. */}
};
const [restoring,setRestoring]=useState(true);
const [restoreError,setRestoreError]=useState(false);
const [attempt,setAttempt]=useState(0);
function resume(t:string){
  sessionStorage.setItem('twiggy-token',t);
  setEmail(sessionStorage.getItem('twiggy-email')||'');
  setRestoreError(false);
  setRestoring(true);
  setAttempt(n=>n+1);
}
useEffect(()=>{
  const t=sessionStorage.getItem('twiggy-token');
  if(!t){setRestoring(false);return}
  const controller=new AbortController();
  async function restore(){
    try{
      const r=await fetch('/api/chat/history',{cache:'no-store',signal:controller.signal,headers:{Authorization:'Bearer '+t}});
      if(controller.signal.aborted)return;
      if(r.status===401){
        sessionStorage.removeItem('twiggy-token');
        setMode('login');
        setError('Please sign in again to open your conversation.');
        return;
      }
      if(!r.ok)throw Error();
      const data=await r.json();
      if(controller.signal.aborted)return;
      showChat(data);
      setToken(t!);
      void refresh(t!);
    }catch{
      if(!controller.signal.aborted)setRestoreError(true);
    }finally{
      if(!controller.signal.aborted)setRestoring(false);
    }
  }
  void restore();
  return ()=>controller.abort();
},[attempt]);
async function openChat(id?:string){
  if(busy||id===active)return;
  setBusy(true);
  try{
    const data=await api(id?'chat/open/'+id:'chat/new',{});
    showChat(data);
  }catch{setError('Could not open the conversation. Please try again.')}
  finally{setBusy(false)}
}
useEffect(()=>{
  if(!token||busy)return;
  let stopped=false;
  let id=setTimeout(poll,5000);
  async function poll(){
    await refresh();
    if(!stopped)id=setTimeout(poll,5000);
  }
  return ()=>{stopped=true;clearTimeout(id)};
},[token,busy]);
useEffect(()=>{const active=orders.find(o=>!['DELIVERED','CANCELLED'].includes(o.status));if(!active||!token)return;const ctrl=new AbortController();(async()=>{try{const r=await fetch('/api/orders/'+active.order_id+'/events',{headers:{Authorization:'Bearer '+token},signal:ctrl.signal});if(!r.body)return;const rd=r.body.getReader(),dec=new TextDecoder();let buf='';while(true){const x=await rd.read();if(x.done)break;buf+=dec.decode(x.value,{stream:true});let i;while((i=buf.indexOf('\n\n'))>=0){const line=buf.slice(0,i);buf=buf.slice(i+2);if(line.startsWith('data: ')){const order=JSON.parse(line.slice(6));setOrders(prev=>prev.map(o=>o.order_id===order.order_id?order:o))}}}}catch{}})();return()=>ctrl.abort()},[token,orders.find(o=>!['DELIVERED','CANCELLED'].includes(o.status))?.order_id]);
useEffect(() => {
  void end.current?.scrollIntoView({behavior: 'smooth'});
}, [messages]);
const [registered,setRegistered]=useState(false);
async function enter(){
  if(busy)return;
  setBusy(true);
  setError('');
  setRegistered(false);
  try{
    const credentials={email:email.trim(),password};
    if(mode==='signup'){
      await api('signup',{...credentials,profile:{...profile,address:profile.address.trim()||'City centre'}});
      setEmail(credentials.email);
      setPassword('');
      setMode('login');
      setRegistered(true);
      return;
    }
    const result=await api('login',credentials);
    sessionStorage.setItem('twiggy-email',credentials.email.toLowerCase());
    setEmail(credentials.email.toLowerCase());
    setPassword('');
    resume(result.token);
  }catch(e){
    setError(e instanceof Error?e.message:'Unable to continue. Please try again.');
  }finally{setBusy(false)}
}
function updateMessage(fn:(m:Message)=>Message){setMessages(prev=>prev.map((m,i)=>i===prev.length-1?fn(m):m))}
async function send(value=text,dishId?:string){if(!value.trim()||busy||!token)return;if(messages.length===1)setThreads(old=>old.map(chat=>chat.id===active?{...chat,title:value.trim().slice(0,72)}:chat));
setText('');setBusy(true);setPending(false);setError('');setMessages(old=>[...old,{role:'user',text:value,tools:[]},{role:'genie',text:'',tools:[]}]);
const controller=new AbortController();
const deadline=setTimeout(()=>controller.abort(),60000);
let failure='The connection was interrupted. Check your cart and orders before retrying.';
try{const r=await fetch('/api/chat',{signal:controller.signal,method:'POST',headers:{'Content-Type':'application/json','Authorization':'Bearer '+token},body:JSON.stringify({message:value,conversation_id:active,dish_id:dishId})});if(r.status===401)failure='Your session expired. Sign in again to continue.';if(!r.ok||!r.body)throw Error('Chat unavailable');const reader=r.body.getReader(),decoder=new TextDecoder();let buffer='';while(true){const {done,value:chunk}=await reader.read();if(done)throw Error('Incomplete response');buffer+=decoder.decode(chunk,{stream:true});let split;while((split=buffer.indexOf('\n\n'))>=0){const line=buffer.slice(0,split);buffer=buffer.slice(split+2);if(!line.startsWith('data: '))continue;const event=JSON.parse(line.slice(6));if(event.type==='tool')updateMessage(m=>({...m,tools:[...m.tools,event.tool]}));if(event.type==='delta')updateMessage(m=>({...m,text:m.text+event.text}));if(event.type==='done'&&event.message){clearTimeout(deadline);updateMessage(m=>({...m,text:event.message}));setPending(event.kind==='preview');if(event.kind==='ordered')setExpires(0);if(voice&&'speechSynthesis'in window){const utter=new SpeechSynthesisUtterance(event.message);utter.lang='en-IN';speechSynthesis.speak(utter)}
        void reader.cancel().catch(()=>{});
        void refresh();
        return;
      }
      if(event.type==='error'){
        failure=event.message||failure;
        throw Error(failure);
      }
    }
  }
}catch{
  if(controller.signal.aborted)failure='The request timed out. Check your cart and orders before retrying.';
  updateMessage(m=>({...m,text:failure}));
}finally{
  clearTimeout(deadline);
  setBusy(false);
}
}
function mic(){const w=window as any;const Speech=w.SpeechRecognition||w.webkitSpeechRecognition;if(!Speech){setError('Speech recognition is not supported in this browser.');return}const rec=new Speech();rec.lang='en-IN';rec.onresult=(e:any)=>setText(e.results[0][0].transcript);rec.onerror=()=>setError('Microphone unavailable.');rec.start()}
function fields(){return <div className="fields"><label>City<select value={profile.city} onChange={e=>setProfile({...profile,city:e.target.value})}>{['Mumbai','Bengaluru','Delhi','Hyderabad','Chennai','Pune'].map(c=><option key={c}>{c}</option>)}</select></label><label>Diet<select value={profile.diet} onChange={e=>setProfile({...profile,diet:e.target.value})}>{['veg','jain','eggetarian','nonveg'].map(d=><option key={d}>{d}</option>)}</select></label><label>Default budget (₹)<input type="number" min="1" value={profile.budget} onChange={e=>setProfile({...profile,budget:+e.target.value})}/></label><label>Address<input placeholder="Delivery address" value={profile.address} onChange={e=>setProfile({...profile,address:e.target.value})}/></label><label className="wide">Allergies<div className="chips">{['peanut','tree_nut','dairy','gluten','soy','egg','shellfish'].map(a=><button key={a} type="button" className={profile.allergens.includes(a)?'selected':''} onClick={()=>setProfile({...profile,allergens:profile.allergens.includes(a)?profile.allergens.filter(x=>x!==a):[...profile.allergens,a]})}>{a.replace('_',' ')}</button>)}</div></label></div>}
if(restoring||restoreError)return <main style={{minHeight:'100vh',display:'grid',placeItems:'center'}}><section role="status">
  {restoreError?<><p>Couldn?t load your conversation.</p><button onClick={()=>resume(sessionStorage.getItem('twiggy-token')!)}>Retry</button></>:<p>Opening your chat?</p>}
</section></main>;
if(!token)return <main className="welcome"><ThemeToggle/><div className="welcomeArt"><div className="brand"><span>✦</span> twiggy genie</div><h1>Good food.<br/>Less searching.<br/><em>More living.</em></h1><p>Your cravings, dietary preferences and budget — in one conversation.</p><div className="foodstack"><div>🥘</div><div>🍜</div><div>🥗</div></div><small>Find your next meal and track it to your door.</small></div><section className="welcomeForm"><div className="overline">LET’S GET YOU FED</div><h2>{mode==='signup'?'Your table awaits.':'Welcome back.'}</h2>
<p>{mode==='signup'?'Set up your preferences to get started.':'Sign in to continue your conversations and orders.'}</p>
<div className="tabs">
  {['signup','login'].map(m=><button key={m} type="button" disabled={busy} aria-pressed={mode===m}
    className={mode===m?'active':''} onClick={()=>{
      if(mode!==m){setMode(m);setPassword('');setError('');setRegistered(false)}
    }}>{m==='signup'?'Sign up':'Sign in'}</button>)}
</div>
{registered&&<p className="registrationNotice" role="status">Account created! Please sign in to start chatting with Genie.</p>}
<form key={mode} onSubmit={event=>{event.preventDefault();void enter()}}>
  <div className="fields">
    <label>Email<input type="email" name="email" autoComplete="username" required disabled={busy} value={email} onChange={e=>setEmail(e.target.value)}/></label>
    <label>Password<input type="password" name="password" autoComplete={mode==='signup'?'new-password':'current-password'} required minLength={mode==='signup'?8:1} maxLength={128} disabled={busy} value={password} onChange={e=>setPassword(e.target.value)}/></label>
  </div>
  {mode==='signup'&&fields()}
  <button className="primary wide" type="submit" disabled={busy}>
    {mode==='signup'?(busy?'Creating account?':'Create account'):(busy?'Signing in?':'Sign in to Genie')}
  </button>
  {error&&<p role="alert" className="error">{error}</p>}
</form></section></main>;
return <main className={'shell appTab tab'+tab}>
<nav className="dock" aria-label="Main navigation">{tabs.map((name,i)=><button key={name} aria-current={tab===i?'page':undefined} onClick={()=>{setTab(i);setError('')}}><svg viewBox="0 0 24 24" aria-hidden="true"><path d={icons[i]}/></svg>{name}{i===2&&cart.items.length>0&&<sup>{cart.items.reduce((n,item)=>n+item.quantity,0)}</sup>}</button>)}</nav>
{tab!==0&&error&&<button className="toast" onClick={()=>setError('')}>{error} ×</button>}
{tab===1&&<Browse token={token} city={profile.city} items={cart.items} total={cart.total} checkout={()=>setTab(2)} busy={busy} change={change}/>}
{tab===4&&<section className="account"><ThemeToggle/><h1>Profile</h1><p className="accountEmail"><span>Signed in as</span><strong>{email}</strong></p><h3>{profile.city}</h3><p>{profile.address}</p><p>{profile.diet} · ₹{profile.budget} budget</p><p>Allergies: {profile.allergens.join(', ')||'None saved'}</p><button className="primary" disabled={busy} onClick={()=>setEdit(true)}>My preferences</button><button className="nav logout" disabled={busy} onClick={()=>{revision.current++;setTab(0);setThreads([]);setActive('');setPending(false);setOrders([]);setProfile(blank);setText('');setError('');setEmail('');setMode('login');sessionStorage.removeItem('twiggy-token');sessionStorage.removeItem('twiggy-email');setToken('');setMessages([starter]);setCart({items:[],total:0,eta_minutes:0,budget:500})}}>Sign out</button></section>}<aside className="sidebar"><div className="brand"><span>✦</span> twiggy genie</div><div className="side-label">WORKSPACE</div><button className="nav active" disabled={busy} onClick={()=>openChat()}>✦ &nbsp; New conversation</button><button className="nav" onClick={()=>setEdit(true)}>◉ &nbsp; My preferences</button><div className="side-label">CONVERSATIONS</div>
<nav className="savedChats" aria-label="Saved conversations">
{threads.map(chat=><button key={chat.id} className="nav" title={chat.title} aria-label={'Open conversation: '+chat.title} aria-current={chat.id===active?'page':undefined} disabled={busy} onClick={()=>openChat(chat.id)}>{chat.title}</button>)}
</nav><div className="side-label">YOUR PREFERENCES</div><div className="profileCard"><strong>📍 {profile.city}</strong><span>{profile.address}</span><div className="chips"><span>{profile.diet}</span><span>₹{profile.budget}</span>{profile.allergens.map(a=><span key={a}>{a} free</span>)}</div></div><div className="safe"><span>🛡</span><div><b>Safety first</b><small>Diet and allergies are enforced at checkout.</small></div></div><button className="nav logout" disabled={busy} onClick={()=>{revision.current++;setTab(0);setThreads([]);setActive('');setPending(false);setOrders([]);setProfile(blank);setText('');setError('');setEmail('');setMode('login');sessionStorage.removeItem('twiggy-token');sessionStorage.removeItem('twiggy-email');setToken('');setMessages([starter]);setCart({items:[],total:0,eta_minutes:0,budget:500})}}>Sign out</button></aside><section className="chat"><header><select aria-label="Switch conversation" className="chatPicker" disabled={busy} value={active} onChange={e=>openChat(e.target.value||undefined)}>
<option value="">+ New conversation</option>
{threads.map(chat=><option key={chat.id} value={chat.id}>{chat.title}</option>)}
</select><div><b>Genie</b><small> <i/> Ready to help</small></div><ThemeToggle/><button className="iconBtn" onClick={()=>setVoice(!voice)} title="Toggle spoken replies">{voice?"🔊":"🔇"}</button><button className="iconBtn mobile" onClick={()=>setEdit(true)}>⚙</button></header><div className="thread">
{orders.filter(o=>!['DELIVERED','CANCELLED'].includes(o.status)).map(o=>
  <div className="trackingNotice" role="status" key={o.order_id}>
    <b>{orderCount(o)} &middot; {o.status.replaceAll('_',' ').toLowerCase()} &middot; &#8377;{o.total}</b>
    <div>{o.items.map(item=>item.quantity+' \u00d7 '+item.name).join(', ')}</div>
  </div>)}
{messages.length===1&&<div className="intro"><div className="genieIcon">✦</div><h1>What are you craving?</h1><p>Discover meals that fit your day.</p><div className="ideas">{ideas.map(([icon,title,desc])=><button key={title} onClick={()=>send(desc)}><span>{icon}</span><b>{title}</b><small>{desc}</small></button>)}</div></div>}{messages.map((m,i)=><div key={i} className={'message '+m.role}>{m.role==='genie'&&<div className="avatar">✦</div>}<div className="bubble"><p>{m.text||'Thinking…'}</p></div></div>)}{!pending&&!busy&&cart.items.length>0&&<div className="confirm"><button className="primary" onClick={()=>send('Review cart')}>Review cart</button></div>}{pending&&!busy&&<div className="confirm"><button className="primary" onClick={()=>send('yes')}>Confirm order</button><button onClick={()=>send('no')}>Not now</button></div>}<div ref={end}/></div><div className="composer">{error&&<small className="error">{error}</small>}<form onSubmit={e=>{e.preventDefault();send()}}><button type="button" onClick={mic} title="Voice input" aria-label="Voice input">🎙️</button><input value={text} onChange={e=>setText(e.target.value)} placeholder="Tell Genie what you’re craving…" disabled={busy}/><button className="send" disabled={busy||!text.trim()} type="submit">↑</button></form><small>Genie checks your diet, allergies, and budget before ordering.</small></div></section><aside className="cart"><div className="basket"><div className="cartHead"><h2>Your cart</h2><span>{cart.items.reduce((sum,item)=>sum+item.quantity,0)} {cart.items.length===1&&cart.items[0].quantity===1?'item':'items'}</span></div>{cart.items.length===0?<div className="empty"><div>🛍️</div><h3>Nothing in your cart yet</h3><p>Ask Genie to find something delicious.</p></div>:<>{cart.items.map(i=><div className="item" key={i.id}><div><b>{i.name}</b><small>{i.restaurant_name}</small><small>Qty {i.quantity} · {i.eta_minutes} min</small></div><Step id={i.id} name={i.name} busy={busy} count={i.quantity} change={change}/><strong>₹{i.line_total}</strong></div>)}<div className="totals"><span>Estimated delivery</span><b>{cart.eta_minutes} min</b><span>Total</span><strong>₹{cart.total}</strong><span>Budget</span><b>₹{cart.budget}</b></div></>}{cart.items.length>0?<button className="primary" disabled={busy} onClick={review}>Review cart with Genie</button>:<button onClick={()=>setTab(1)}>Browse restaurants</button>}<CartActions key={active+':'+String(expires)} token={token} expires={expires} busy={busy} send={(v:string,id?:string)=>{setTab(0);return send(v,id)}}/></div><div className="orders"><h3>Order tracking</h3>{orders.length?orders.slice().reverse().map(o=><div className="order" key={o.order_id}><OrderContents order={o}/><div className="status">{o.status.replaceAll('_',' ')}</div><div className="steps">{['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED'].map((s,i)=><i key={s} className={i<=['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED'].indexOf(o.status)?'done':''}/>)}</div></div>):<p>No recent orders.</p>}</div></aside>{edit&&<div className="overlay"><section className="modal"><div className="row"><h2>Your preferences</h2><button onClick={()=>setEdit(false)}>✕</button></div>{fields()}<p>Changes reset confirmation and group links. Raising your budget adds pending items that fit for review.</p><button className="primary" onClick={async()=>{try{await api('profile',profile,'PUT');showChat(await api('chat/history',undefined,'GET'));setEdit(false);setTab(0);refresh()}catch(e){setError(String(e))}}}>Save preferences</button></section></div>}</main>
}
