import os,json,asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI,HTTPException,Request,Depends
from fastapi.responses import JSONResponse,StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel,Field
from . import commerce as c
from .mcp_server import mcp,token_context,invoke
from .agent import run
from starlette.routing import Mount
from starlette.responses import PlainTextResponse

mcp_app=mcp.streamable_http_app()
@asynccontextmanager
async def lifespan(app):
    c.init()
    async with mcp.session_manager.run():yield
app=FastAPI(title='Twiggy Commerce + Genie',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('CORS_ORIGINS','http://localhost:3000').split(','),allow_methods=['GET','POST','PUT'],allow_headers=['Authorization','Content-Type'])
@app.middleware('http')
async def auth_mcp(request,call_next):
    if request.url.path.rstrip('/')=='/mcp':
        header=request.headers.get('authorization','')
        token=header[7:] if header.startswith('Bearer ') else ''
        if not c.authenticated(token):return JSONResponse({'error':'Unauthorized'},401,headers={'WWW-Authenticate':'Bearer'})
        key=token_context.set(token)
        try:return await call_next(request)
        finally:token_context.reset(key)
    return await call_next(request)
def auth(request:Request):
    header=request.headers.get('authorization','')
    if not header.startswith('Bearer ') or not c.authenticated(header[7:]):raise HTTPException(401,'Unauthorized')
    return header[7:]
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
@app.get('/health')
def health():return {'status':'ok','restaurants':len(c.R),'dishes':len(c.D),'agent_mode':'gemini-enabled' if os.getenv('GEMINI_API_KEY') else 'deterministic fallback'}
@app.post('/api/eval/token')
def eval_token(profile:c.Profile):
    if os.getenv('ENABLE_EVAL_TOKEN','true').lower()!='true':raise HTTPException(403,'Eval mode disabled')
    return {'token':c.new_user(profile)}
@app.post('/api/signup')
def signup(body:Signup):
    if '@' not in body.email:raise HTTPException(422,'Invalid email')
    try:return {'token':c.new_user(body.profile,body.email.lower().strip(),body.password)}
    except Exception as e:
        if 'unique' in str(e).lower():raise HTTPException(409,'Email already registered')
        raise
@app.post('/api/login')
def login(body:Login):return {'token':c.login(body.email.lower().strip(),body.password)}
@app.get('/api/profile')
def profile(token=Depends(auth)):
    with c.state(token) as s:return s['profile']
@app.put('/api/profile')
def edit_profile(body:c.Profile,token=Depends(auth)):
    with c.state(token) as s:
        s['profile']=body.model_dump();s['cart']={};s['limits']={};s['chat']={};c.changed(s)
        return s['profile']
@app.get('/api/cart')
def get_cart(token=Depends(auth)):
    with c.state(token) as s:return c.cart(s)
@app.get('/api/orders')
def orders(token=Depends(auth)):
    with c.state(token) as s:return [c.track(s,k) for k in s['orders']]
@app.get('/api/restaurants')
def restaurants(city:str|None=None,cuisine:str|None=None,max_price:int|None=None,max_eta_minutes:int|None=None,min_rating:float|None=None,token=Depends(auth)):
    return invoke(token,'search_restaurants',dict(city=city,cuisine=cuisine,max_price=max_price,max_eta_minutes=max_eta_minutes,min_rating=min_rating)).model_dump()
@app.get('/api/restaurants/{restaurant_id}/menu')
def menu(restaurant_id:str,token=Depends(auth)):
    return invoke(token,'get_menu',{'restaurant_id':restaurant_id}).model_dump()
@app.post('/api/tools/{name}')
async def api_tool(name:str,request:Request,token=Depends(auth)):
    # SDK validates arguments consistently; only expose its registered tools.
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    import httpx
    async with httpx.AsyncClient(headers={'Authorization':'Bearer '+token},timeout=30,trust_env=False) as client, streamable_http_client(local_mcp(),http_client=client) as (rd,wr,_):
        async with ClientSession(rd,wr) as session:
            await session.initialize()
            result=await session.call_tool(name,await request.json())
            return result.structuredContent or {'ok':False,'error':str(result.content)}
def local_mcp():return os.getenv('INTERNAL_MCP_URL','http://127.0.0.1:8000/mcp')
locks={}
@app.post('/api/chat')
async def chat(body:Chat,token=Depends(auth)):
    async def stream():
        queue=asyncio.Queue()
        async def work():
            try:
                async with locks.setdefault(c.digest(token),asyncio.Lock()):
                    result=await run(token,body.message,local_mcp(),queue.put)
                # Never return bearer or confirmation IDs to chat UI.
                if 'cart' in result:result['cart'].pop('confirmation_id',None)
                result['trace']=[{'tool':x['tool'],'args':{k:v for k,v in x['args'].items() if k!='confirmation_id'}} for x in result['trace']]
                for word in result['message'].split(' '):
                    await queue.put({'type':'delta','text':word+' '})
                await queue.put({'type':'done',**result})
            except Exception:
                await queue.put({'type':'error','message':'Genie could not complete this request. Please try again.'})
            finally:await queue.put(None)
        task=asyncio.create_task(work())
        try:
            while True:
                event=await queue.get()
                if event is None:break
                yield 'data: '+json.dumps(event)+'\n\n'
        finally:
            if not task.done():task.cancel()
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
app.mount('/',mcp_app)
