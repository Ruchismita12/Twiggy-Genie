import os,json,asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI,HTTPException,Request,Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse,StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel,Field
from . import commerce as c
from . import conversations
from . import extras
from .mcp_server import mcp,token_context,invoke
from .agent import run, provider
from starlette.routing import Mount
from starlette.responses import PlainTextResponse

mcp_app=mcp.streamable_http_app()
@asynccontextmanager
async def lifespan(app):
    with c.database_pool():
        c.init()
        async with mcp.session_manager.run():yield
app=FastAPI(title='Twiggy Commerce + Genie',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('CORS_ORIGINS','http://localhost:3000').split(','),allow_methods=['GET','POST','PUT'],allow_headers=['Authorization','Content-Type'])
@app.middleware('http')
async def auth_mcp(request,call_next):
    if request.url.path.rstrip('/')=='/mcp':
        header=request.headers.get('authorization','')
        token=header[7:] if header.startswith('Bearer ') else ''
        if not await asyncio.to_thread(c.authenticated,token):return JSONResponse({'error':'Unauthorized'},401,headers={'WWW-Authenticate':'Bearer'})
        key=token_context.set(token)
        try:return await call_next(request)
        finally:token_context.reset(key)
    return await call_next(request)
bearer = HTTPBearer(auto_error=False, description="Paste only the token returned by login or the evaluation endpoint.")
def auth(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not credentials or not c.authenticated(credentials.credentials):
        raise HTTPException(401, 'Unauthorized', headers={'WWW-Authenticate': 'Bearer'})
    return credentials.credentials
@app.exception_handler(c.RuleError)
async def rule_error(request,error):return JSONResponse({'detail':str(error)},400)
class Signup(BaseModel):
    email:str=Field(min_length=5,max_length=254)
    password:str=Field(min_length=8,max_length=128)
    profile:c.Profile
class Login(BaseModel):
    email:str
    password:str=Field(max_length=128)
class Chat(BaseModel):
    message:str=Field(min_length=1,max_length=2000)
    conversation_id:str|None=None
    dish_id:str|None=Field(default=None,max_length=64)
@app.get('/health')
def health():
    return {'status':'ok','restaurants':len(c.R),'dishes':len(c.D),
            'database':'postgresql' if c.PG else 'sqlite','agent_mode':provider()}
@app.post('/api/eval/token')
def eval_token(profile:c.Profile):
    if os.getenv('ENABLE_EVAL_TOKEN','true').lower()!='true':raise HTTPException(403,'Eval mode disabled')
    return {'token':c.new_user(profile)}
@app.post('/api/signup')
def signup(body:Signup):
    if '@' not in body.email:raise HTTPException(422,'Invalid email')
    try:
        c.new_user(body.profile,body.email.lower().strip(),body.password)
        return {'registered':True}
    except Exception as e:
        if 'unique' in str(e).lower():raise HTTPException(409,'Email already registered')
        raise
@app.post('/api/login')
def login(body:Login):return {'token':c.login(body.email.lower().strip(),body.password)}
@app.get('/api/profile', responses={401: {'description': 'Missing or invalid bearer token'}})
def profile(token=Depends(auth)):
    with c.state(token) as s:return s['profile']
@app.put('/api/profile')
def edit_profile(body:c.Profile,token=Depends(auth)):
    with c.state(token) as s:
        updated=body.model_dump()
        old=s['profile']
        s['profile']=updated
        s.pop('invite',None)
        if any(old.get(k)!=v for k,v in updated.items() if k!='budget'):
            s['cart']={}
            s['limits']={}
        elif old['budget']!=updated['budget']:
            s['limits']['budget']=updated['budget']
            if c.cart(s)['total']>updated['budget']:
                s['cart']={}
        s['chat']={}
        c.changed(s)
        return s['profile']
@app.get('/api/cart')
def get_cart(token=Depends(auth)):
    with c.state(token) as s:return c.cart(s)

@app.get('/api/workspace')
def workspace(token=Depends(auth)):
    with c.state(token) as s:
        return {'cart':c.cart(s),'orders':[c.track(s,k) for k in s['orders']],
                'pending':bool(s['chat'].get('pending')),'invite_expires':s.get('invite',{}).get('expires')}
@app.get('/api/orders')
def orders(token=Depends(auth)):
    with c.state(token) as s:return [c.track(s,k) for k in s['orders']]
@app.get('/api/restaurants')
def restaurants(city:str|None=None,cuisine:str|None=None,max_price:int|None=None,max_eta_minutes:int|None=None,min_rating:float|None=None,veg_only:bool=False,token=Depends(auth)):
    return invoke(token,'search_restaurants',dict(city=city,cuisine=cuisine,max_price=max_price,max_eta_minutes=max_eta_minutes,min_rating=min_rating,veg_only=veg_only)).model_dump()
@app.get('/api/restaurants/{restaurant_id}/menu')
def menu(restaurant_id:str,token=Depends(auth)):
    return invoke(token,'get_menu',{'restaurant_id':restaurant_id}).model_dump()
@app.post('/api/tools/{name}')
async def api_tool(name:str,arguments:dict | None=None,token=Depends(auth)):
    # SDK validates arguments consistently; only expose its registered tools.
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    import httpx
    async with httpx.AsyncClient(headers={'Authorization':'Bearer '+token},timeout=30,trust_env=False) as client, streamable_http_client(local_mcp(),http_client=client) as (rd,wr,_):
        async with ClientSession(rd,wr) as session:
            await session.initialize()
            result=await session.call_tool(name,arguments or {})
            return result.structuredContent or {'ok':False,'error':str(result.content)}
def local_mcp():return os.getenv('INTERNAL_MCP_URL','http://127.0.0.1:8000/mcp')
locks={}
chat_tasks=set()

def conversation(token, restart=False, target=None):
    import time
    with c.state(token) as s:
        conversations.initialize(s)
        if restart or target:
            conversations.switch(s,target)
        pending=s['chat'].get('pending')
        confirm=s.get('confirm') or {}
        valid=(pending=='high' and s.get('high_challenge')==s['version']) or (
            pending and confirm.get('expires',0)>time.time() and
            confirm.get('version')==s['version'] and confirm.get('hash')==c.digest(pending))
        return {**conversations.summary(s),'profile':s['profile'],'messages':s['history'],
                'pending':bool(valid)}

@app.get('/api/chat/history')
async def history(token=Depends(auth)):
    async with locks.setdefault(c.digest(token),asyncio.Lock()):
        return await asyncio.to_thread(conversation,token)

@app.post('/api/chat/new')
async def new_chat(token=Depends(auth)):
    async with locks.setdefault(c.digest(token),asyncio.Lock()):
        return await asyncio.to_thread(conversation,token,True)

@app.post('/api/chat/open/{conversation_id}')
async def open_chat(conversation_id:str,token=Depends(auth)):
    async with locks.setdefault(c.digest(token),asyncio.Lock()):
        return await asyncio.to_thread(conversation,token,False,conversation_id)

def save_message(token,role,text,tools,expected=None):
    with c.state(token) as s:
        conversations.initialize(s)
        if expected and expected!=s['active_id']:
            return False
        s.setdefault('history',[]).append({'role':role,'text':text,'tools':tools})
        return True

@app.post('/api/chat')
async def chat(body:Chat,token=Depends(auth)):
    async def stream():
        queue=asyncio.Queue()
        async def work():
            try:
                async with locks.setdefault(c.digest(token),asyncio.Lock()):
                    if not await asyncio.to_thread(save_message,token,'user',body.message,[],body.conversation_id):
                        await queue.put({'type':'error','message':'The active conversation changed. Refresh to reopen it.'})
                        return
                    try:
                        options={'dish_id':body.dish_id} if body.dish_id is not None else {}
                        result=await asyncio.wait_for(run(token,body.message,local_mcp(),queue.put,**options),timeout=45)
                    except asyncio.TimeoutError:
                        message='This request timed out. Check your cart and orders before retrying.'
                        await asyncio.to_thread(save_message,token,'genie',message,[])
                        await queue.put({'type':'error','message':message})
                        return
                    except Exception:
                        await asyncio.to_thread(save_message,token,'genie','Genie could not complete this request. Please try again.',[])
                        raise
                    await asyncio.to_thread(save_message,token,'genie',result['message'],
                                            [x['tool'] for x in result['trace']])
                # Never return bearer or confirmation IDs to chat UI.
                if 'cart' in result:result['cart'].pop('confirmation_id',None)
                result['trace']=[{'tool':x['tool'],'args':{k:v for k,v in x['args'].items() if k!='confirmation_id'}} for x in result['trace']]
                for word in result['message'].split(' '):
                    await queue.put({'type':'delta','text':word+' '})
                await queue.put({'type':'done',**result})
            except Exception:
                await queue.put({'type':'error','message':'Genie could not complete this request. Please try again.'})
            finally:await queue.put(None)
        # A browser refresh disconnects SSE. Finish the accepted turn for history.
        task=asyncio.create_task(work())
        chat_tasks.add(task)
        task.add_done_callback(chat_tasks.discard)
        while True:
            try:
                event=await asyncio.wait_for(queue.get(),timeout=8)
            except asyncio.TimeoutError:
                yield ': keep-alive\n\n'
                continue
            if event is None:break
            yield 'data: '+json.dumps(event)+'\n\n'
    return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})
@app.get('/api/orders/{order_id}/events')
async def events(order_id:str,token=Depends(auth)):
    with c.state(token) as s:c.track(s,order_id)
    async def stream():
        while True:
            with c.state(token) as s:o=c.track(s,order_id)
            yield 'data: '+json.dumps(o)+'\n\n'
            if o['status'] in ('DELIVERED','CANCELLED'):break
            await asyncio.sleep(2)
    return StreamingResponse(stream(),media_type='text/event-stream')
app.include_router(extras.routes(auth))
app.mount('/',mcp_app)
