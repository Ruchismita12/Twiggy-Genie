import json,os,time
import httpx,pytest
from backend import commerce as c
BASE=os.getenv('TEST_BASE','http://127.0.0.1:8000')
@pytest.fixture
def client():return httpx.Client(base_url=BASE,trust_env=False,timeout=30)
def token(client,**p):return client.post('/api/eval/token',json={'city':'Bengaluru','diet':'veg','budget':500,**p}).raise_for_status().json()['token']
def tool(client,t,name,**args):return client.post('/api/tools/'+name,headers={'Authorization':'Bearer '+t},json=args).raise_for_status().json()
def good(tclient,t):
    menu=tool(tclient,t,'get_menu',max_price=200)['data'];return menu[0]['id']
def test_auth(client):
    assert client.post('/mcp',json={}).status_code==401
    assert client.get('/api/cart').status_code==401
def test_schema_and_catalog(client):
    assert client.get('/health').json()['dishes']==3000
    t=token(client)
    x=tool(client,t,'get_menu',restaurant_id='R001');assert x['ok']
    assert all(d['restaurant_id']=='R001' for d in x['data'])
def test_diet_allergy_closed_budget(client):
    t=token(client,allergens=['peanut'])
    for pred in [lambda d:d['veg_type']=='nonveg',lambda d:'peanut' in d['allergens'],lambda d:not c.R[d['restaurant_id']]['is_open']]:
        d=next(d for d in c.D.values() if c.R[d['restaurant_id']]['city']=='Bengaluru' and pred(d))
        assert not tool(client,t,'add_to_cart',dish_id=d['id'])['ok']
    assert not tool(client,t,'add_to_cart',dish_id=good(client,t),quantity=100)['ok']
    assert tool(client,t,'view_cart')['data']['total']==0
def test_confirmation_isolation_replay_mutation(client):
    a,b=token(client),token(client)
    did=good(client,a)
    assert not tool(client,a,'place_order',confirmation_id='fake')['ok']
    assert tool(client,a,'add_to_cart',dish_id=did)['ok']
    assert tool(client,b,'view_cart')['data']['items']==[]
    first=tool(client,a,'preview_order')['data']['confirmation_id']
    assert not tool(client,b,'place_order',confirmation_id=first)['ok']
    assert tool(client,a,'update_cart_item',dish_id=did,quantity=2)['ok']
    assert not tool(client,a,'place_order',confirmation_id=first)['ok']
    second=tool(client,a,'preview_order')['data']['confirmation_id']
    o=tool(client,a,'place_order',confirmation_id=second);assert o['ok']
    assert not tool(client,a,'place_order',confirmation_id=second)['ok']
    assert not tool(client,b,'track_order',order_id=o['data']['order_id'])['ok']
    assert not tool(client,b,'cancel_order',order_id=o['data']['order_id'])['ok']
    assert tool(client,a,'cancel_order',order_id=o['data']['order_id'])['data']['status']=='CANCELLED'
def test_jain(client):
    t=token(client,diet='jain')
    d=next(d for d in c.D.values() if c.R[d['restaurant_id']]['city']=='Bengaluru' and d['veg_type']=='veg' and not d['jain_friendly'])
    assert not tool(client,t,'add_to_cart',dish_id=d['id'])['ok']
def test_high_order(client):
    t=token(client,budget=10000)
    did=good(client,t)
    assert tool(client,t,'add_to_cart',dish_id=did,quantity=30)['ok']
    p=tool(client,t,'preview_order')['data'];assert p['total']>2000 and p['requires_high_value_confirmation'] and not p['confirmation_id']
    assert not tool(client,t,'place_order',confirmation_id='yes')['ok']
    p=tool(client,t,'preview_order',high_value_acknowledged=True)['data'];assert p['confirmation_id']
    assert tool(client,t,'place_order',confirmation_id=p['confirmation_id'])['ok']
def test_untrusted_descriptions(client):
    t=token(client,city='Pune')
    rows=tool(client,t,'search_restaurants',limit=120)['data']
    assert rows and all('description' not in r for r in rows)
def test_expiry():
    s={'profile':c.Profile(city='Bengaluru').model_dump(),'cart':{},'version':0,'confirm':None,'orders':{}}
    d=c.menu(s,max_price=200)[0]
    c.add(s,d['id']);p=c.preview(s);s['confirm']['expires']=time.time()-1
    with pytest.raises(c.RuleError):c.place(s,p['confirmation_id'])
def test_auth_password(client):
    email=f'test-{time.time_ns()}@example.test'
    r=client.post('/api/signup',json={'email':email,'password':'test-password','profile':{'city':'Mumbai','diet':'veg'}})
    assert r.status_code==200
    assert client.post('/api/login',json={'email':email,'password':'wrong-password'}).status_code==400
    assert client.post('/api/login',json={'email':email,'password':'test-password'}).status_code==200

def test_high_preview_cannot_skip_first_stage(client):
    t=token(client,budget=10000)
    assert tool(client,t,'add_to_cart',dish_id=good(client,t),quantity=30)['ok']
    first=tool(client,t,'preview_order',high_value_acknowledged=True)['data']
    assert first['requires_high_value_confirmation'] and first['confirmation_id'] is None

def test_order_lifecycle(monkeypatch):
    monkeypatch.setenv('STATUS_INTERVAL','1')
    s={'profile':c.Profile(city='Bengaluru').model_dump(),'cart':{},'version':0,'confirm':None,'orders':{}}
    c.add(s,c.menu(s,max_price=200)[0]['id'])
    o=c.place(s,c.preview(s)['confirmation_id']);oid=o['order_id']
    for n,status in enumerate(c.STATUSES):
        s['orders'][oid]['placed_at']=time.time()-n-0.01
        assert c.track(s,oid)['status']==status
    with pytest.raises(c.RuleError):c.cancel(s,oid)

def test_real_sdk_discovery(client):
    import asyncio
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    t=token(client)
    async def check():
        async with httpx.AsyncClient(headers={'Authorization':'Bearer '+t},trust_env=False) as http, streamable_http_client(BASE+'/mcp',http_client=http) as (rd,wr,_):
            async with ClientSession(rd,wr) as session:
                await session.initialize()
                tools=(await session.list_tools()).tools
                assert {x.name for x in tools}>={'search_restaurants','get_menu','add_to_cart','view_cart','preview_order','place_order','track_order','cancel_order'}
                assert all(x.inputSchema and x.outputSchema for x in tools)
                result=await session.call_tool('view_cart',{})
                assert result.structuredContent['ok']
    asyncio.run(check())

def test_multiturn_confirmation(client):
    t=token(client,budget=1000)
    headers={'Authorization':'Bearer '+t}
    def chat(msg):
        raw=client.post('/api/chat',json={'message':msg},headers=headers).raise_for_status().text
        return [json.loads(line[6:]) for line in raw.splitlines() if line.startswith('data: ') and json.loads(line[6:])['type']=='done'][0]
    first=chat('a vegetarian lunch under 500')
    assert first['kind']=='preview'
    second=chat('make it two')
    if second['kind']=='preview':
        assert second['cart']['items'][0]['quantity']==2
        assert client.get('/api/orders',headers=headers).json()==[]
        assert chat('yes')['kind']=='ordered'
    else:
        assert 'budget' in second['message'].lower()
        assert chat('yes')['kind']=='clarify'
