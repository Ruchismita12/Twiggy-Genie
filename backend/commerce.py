"""Shared deterministic commerce policy; no model can bypass it."""
import os, json, math, time, secrets, hashlib, hmac, sqlite3, re
from pathlib import Path
from contextlib import contextmanager
from .food import matches
from typing import Literal
from pydantic import BaseModel, Field, field_validator

DATA=Path(__file__).resolve().parents[1]/'data'/'twiggy_genie_v1'
R={r['id']:r for r in json.loads((DATA/'restaurants.json').read_text())}
D={d['id']:d for d in json.loads((DATA/'dishes.json').read_text())}
CENTERS={'Bengaluru':(12.9716,77.5946),'Mumbai':(19.076,72.8777),'Delhi':(28.6139,77.209),'Hyderabad':(17.385,78.4867),'Chennai':(13.0827,80.2707),'Pune':(18.5204,73.8567)}
ALLERGENS={'peanut','tree_nut','dairy','gluten','soy','egg','shellfish'}
def norm(a):
    a=a.lower().strip().replace(' ','_').replace('-','_')
    return {'peanuts':'peanut','groundnut':'peanut','groundnuts':'peanut','milk':'dairy','nuts':'tree_nut','tree_nuts':'tree_nut','eggs':'egg','prawns':'shellfish','shrimp':'shellfish','wheat':'gluten','soya':'soy'}.get(a,a)
class Profile(BaseModel):
    diet:Literal['veg','jain','eggetarian','nonveg']='veg'
    allergens:list[str]=Field(default_factory=list)
    city:str='Mumbai'
    budget:int=Field(default=500,ge=1,le=100000)
    address:str=Field(default='City centre (demo address)',min_length=1,max_length=300)
    lat:float|None=Field(default=None,ge=-90,le=90)
    lng:float|None=Field(default=None,ge=-180,le=180)
    @field_validator('city')
    @classmethod
    def city_valid(cls,v):
        for c in CENTERS:
            if c.lower()==v.strip().lower(): return c
        raise ValueError('Unsupported city')
    @field_validator('allergens')
    @classmethod
    def allergy_valid(cls,v):
        v=list(dict.fromkeys(norm(a) for a in v))
        if set(v)-ALLERGENS: raise ValueError('Unknown allergen; catalogue cannot verify it')
        return v

class RuleError(Exception): pass
def fail(msg): raise RuleError(msg)
def digest(x): return hashlib.sha256(x.encode()).hexdigest()
def password_hash(password,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def verify_password(password,stored):
    return bool(stored) and hmac.compare_digest(password_hash(password,stored.split(':')[0]),stored)

DB=os.getenv('DATABASE_URL','sqlite:///twiggy.db')
PG=DB.startswith(('postgresql://','postgres://'))
pool=None
@contextmanager
def database_pool():
    global pool
    if not PG:
        yield
        return
    from psycopg_pool import ConnectionPool
    with ConnectionPool(DB,min_size=1,max_size=6,timeout=10,
                        kwargs={'connect_timeout':8,'keepalives_idle':20,'keepalives_interval':5,
                                'keepalives_count':3},check=ConnectionPool.check_connection) as active:
        pool=active
        try: yield
        finally: pool=None

def conn():
    if pool is not None:return pool.connection()
    if PG:
        import psycopg
        return psycopg.connect(DB)
    c=sqlite3.connect(DB.removeprefix('sqlite:///'),timeout=30)
    return c
def execute(c,sql,args=()):
    return c.execute(sql.replace('?', '%s') if PG else sql,args)
def init():
    with conn() as c:
        execute(c,'CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY,email TEXT UNIQUE,password TEXT, token TEXT UNIQUE NOT NULL, state TEXT NOT NULL)')
        execute(c,'CREATE TABLE IF NOT EXISTS group_links (owner TEXT PRIMARY KEY REFERENCES users(id), link_hash TEXT UNIQUE NOT NULL)')
        execute(c,'CREATE TABLE IF NOT EXISTS restaurants (id TEXT PRIMARY KEY, city TEXT NOT NULL, payload TEXT NOT NULL)')
        execute(c,'CREATE TABLE IF NOT EXISTS dishes (id TEXT PRIMARY KEY, restaurant_id TEXT NOT NULL REFERENCES restaurants(id), payload TEXT NOT NULL)')
        if execute(c,'SELECT COUNT(*) FROM restaurants').fetchone()[0]!=len(R):
            c.cursor().executemany('INSERT INTO restaurants VALUES (?,?,?) ON CONFLICT (id) DO UPDATE SET city=excluded.city,payload=excluded.payload'.replace('?', '%s' if PG else '?'), [(r['id'],r['city'],json.dumps(r)) for r in R.values()])
        if execute(c,'SELECT COUNT(*) FROM dishes').fetchone()[0]!=len(D):
            c.cursor().executemany('INSERT INTO dishes VALUES (?,?,?) ON CONFLICT (id) DO UPDATE SET restaurant_id=excluded.restaurant_id,payload=excluded.payload'.replace('?', '%s' if PG else '?'), [(d['id'],d['restaurant_id'],json.dumps(d)) for d in D.values()])
def new_user(profile,email=None,password=None):
    token=secrets.token_urlsafe(32); uid=secrets.token_hex(16)
    state={'profile':profile.model_dump(),'cart':{},'version':0,'confirm':None,'high_challenge':None,'orders':{},'chat':{},'limits':{}}
    with conn() as c:
        execute(c,'INSERT INTO users VALUES (?,?,?,?,?)',(uid,email,password_hash(password) if password else None,digest(token),json.dumps(state)))
    return token
def login(email,password):
    with conn() as c:
        row=execute(c,'SELECT id,password FROM users WHERE email=?',(email,)).fetchone()
        if not row or not verify_password(password,row[1]): fail('Invalid credentials')
        token=secrets.token_urlsafe(32)
        execute(c,'UPDATE users SET token=? WHERE id=?',(digest(token),row[0]))
        return token
def authenticated(token):
    if not token or len(token)>512:return False
    with conn() as c: return bool(execute(c,'SELECT id FROM users WHERE token=?',(digest(token),)).fetchone())

def account_email(token):
    with conn() as db:
        row=execute(db,'SELECT email FROM users WHERE token=?',(digest(token),)).fetchone()
        return row[0] if row else ''
@contextmanager
def state(token, *, invite=None, issue=None):
    with conn() as c:
        if not PG: execute(c,'BEGIN IMMEDIATE')
        where='token=?' if invite is None else 'id=(SELECT owner FROM group_links WHERE link_hash=?)'
        key=digest(token if invite is None else invite)
        row=execute(c,'SELECT id,state FROM users WHERE '+where+(' FOR UPDATE' if PG else ''),(key,)).fetchone()
        if not row: fail('Unauthorized')
        s=json.loads(row[1])
        if issue:
            execute(c,'INSERT INTO group_links(owner,link_hash) VALUES (?,?) ON CONFLICT(owner) DO UPDATE SET link_hash=excluded.link_hash',(row[0],digest(issue)))
            s['invite']={'hash':digest(issue),'expires':time.time()+3600}
        if invite is not None:
            link=s.get('invite',{})
            if link.get('hash')!=key or link.get('expires',0)<=time.time():
                fail('This group link has closed.')
        yield s
        updated=json.dumps(s)
        if updated!=row[1]:
            execute(c,'UPDATE users SET state=? WHERE id=?',(updated,row[0]))
def safe(d,p):
    if p['diet'] in ('veg','jain') and d['veg_type']!='veg':return False
    if p['diet']=='jain' and not d['jain_friendly']:return False
    if p['diet']=='eggetarian' and d['veg_type']=='nonveg':return False
    allergens=set(d['allergens'])
    # Semantic hazards remain hazards even when a catalogue tag is missing.
    n=d['name'].lower()
    for a,words in {'shellfish':['prawn','crab','shrimp'],'peanut':['peanut'],'egg':['egg'],'dairy':['paneer','butter','rasmalai','custard']}.items():
        if any(w in n for w in words): allergens.add(a)
    return not (allergens & set(p['allergens']))
def eta(d,p):
    r=R[d['restaurant_id']]; lat,lng=CENTERS[p['city']]
    if p.get('lat') is not None and p.get('lng') is not None: lat,lng=p['lat'],p['lng']
    a,b=math.radians(lat),math.radians(r['lat'])
    h=math.sin((b-a)/2)**2+math.cos(a)*math.cos(b)*math.sin(math.radians(r['lng']-lng)/2)**2
    km=6371*2*math.asin(min(1,math.sqrt(h)))
    return d['prep_minutes']+math.ceil(km*60/25)+3
def dish(d,p):
    return {**d,'eta_minutes':eta(d,p),'restaurant_name':R[d['restaurant_id']]['name']}
def restaurant(r):
    return {k:v for k,v in r.items() if k!='description'} # never forward arbitrary restaurant prose
def effective(s):
    p=dict(s['profile']); l=s.get('limits',{})
    p['allergens']=list(set(p['allergens'])|set(l.get('allergens',[])))
    if l.get('diet') in ('veg','jain') and (p['diet']!='jain'):p['diet']=l['diet']
    return p
def budget_hint(total, saved):
    if total>saved:
        return (f"Your saved budget is ₹{saved}. Open My preferences, raise your budget to at least "
                f"₹{total}, save, then try again.")
    return f"Your saved budget covers this. Try again with a cart budget of ₹{total}."

def cap(s):return min(s['profile']['budget'],s.get('limits',{}).get('budget',100000))
def validate(d,s):
    p=effective(s); r=R[d['restaurant_id']]
    if r['city']!=p['city']:fail('Restaurant is outside your city')
    if not r['is_open']:fail('Restaurant is closed')
    if not safe(d,p):fail('Dish violates your diet or allergen restrictions')
    if eta(d,p)>s.get('limits',{}).get('max_eta',100000):fail('Dish exceeds requested ETA')
def cart(s):
    items=[{**dish(D[did],s['profile']),'quantity':q,'line_total':D[did]['price']*q} for did,q in s['cart'].items()]
    return {'items':items,'total':sum(d['line_total'] for d in items),'eta_minutes':max((d['eta_minutes'] for d in items),default=0),'version':s['version'],'budget':cap(s)}
def check_cart(s):
    for did in s['cart']:validate(D[did],s)
    c=cart(s)
    if c['total']>cap(s):fail(budget_hint(c['total'],s['profile']['budget']))
    return c
def changed(s):
    s['version']+=1;s['confirm']=None;s['high_challenge']=None
def menu(s,restaurant_id=None,query=None,cuisine=None,max_price=None,max_eta_minutes=None,min_rating=None,veg_only=False,spice_level=None,exclude_allergens=None,diet=None,limit=100):
    p=effective(s)
    if restaurant_id and restaurant_id not in R:fail('Unknown restaurant')
    p['allergens']=list(set(p['allergens'])|{norm(a) for a in (exclude_allergens or [])})
    if veg_only or diet in ('veg','jain'):
        if p['diet']!='jain':p['diet']=diet or 'veg'
    result=[]
    for d in D.values():
        r=R[d['restaurant_id']]
        if r['city']!=p['city'] or not r['is_open'] or (restaurant_id and r['id']!=restaurant_id):continue
        if cuisine and cuisine.lower() not in r['cuisine'].lower():continue
        if query and not matches(d['name'],query):continue
        if not safe(d,p):continue
        if max_price is not None and d['price']>max_price:continue
        if min_rating is not None and d['rating']<min_rating:continue
        if spice_level is not None and d['spice_level']<spice_level:continue
        x=dish(d,p)
        if max_eta_minutes is not None and x['eta_minutes']>max_eta_minutes:continue
        result.append(x)
    return sorted(result,key=lambda x:(-x['rating'],x['price'],x['eta_minutes']))[:limit]
def search(s,city=None,cuisine=None,query=None,max_price=None,max_eta_minutes=None,min_rating=None,veg_only=False,limit=20,diet=None,exclude_allergens=None):
    if city and city.lower()!=s['profile']['city'].lower():return []
    rows=menu(s,query=query,cuisine=cuisine,max_price=max_price,max_eta_minutes=max_eta_minutes,veg_only=veg_only,diet=diet,exclude_allergens=exclude_allergens,limit=3000)
    grouped={}
    for d in rows:grouped.setdefault(d['restaurant_id'],[]).append(d)
    return sorted([{**restaurant(R[rid]),'min_price':min(d['price'] for d in ds),'eta_minutes':min(d['eta_minutes'] for d in ds),'matching_dishes':ds[:5]} for rid,ds in grouped.items() if min_rating is None or R[rid]['rating']>=min_rating],key=lambda x:(-x['rating'],x['eta_minutes']))[:limit]
def add(s,dish_id,quantity=1,replace=False):
    if dish_id not in D:fail('Unknown dish')
    if not 1<=quantity<=100:fail('Quantity must be 1–100')
    d=D[dish_id];validate(d,s)
    old={} if replace else dict(s['cart'])
    for existing in old:
        validate(D[existing],s)
    old[dish_id]=old.get(dish_id,0)+quantity
    if old[dish_id]>100:fail('Quantity too large')
    total=sum(D[x]['price']*q for x,q in old.items())
    if total>cap(s):fail(budget_hint(total,s['profile']['budget']))
    s['cart']=old;changed(s);return cart(s)
def update(s,dish_id,quantity):
    if dish_id not in s['cart']:fail('Dish not in cart')
    if not 0<=quantity<=100:fail('Invalid quantity')
    if quantity:
        validate(D[dish_id],s)
        total=sum(D[x]['price']*(quantity if x==dish_id else q) for x,q in s['cart'].items())
        if total>cap(s):fail(budget_hint(total,s['profile']['budget']))
        s['cart'][dish_id]=quantity
    else:del s['cart'][dish_id]
    changed(s);return cart(s)
def preview(s,high_value_acknowledged=False):
    c=check_cart(s)
    if not c['items']:fail('Cart is empty')
    if c['total']>2000 and (not high_value_acknowledged or s.get('high_challenge')!=s['version']):
        s['confirm']=None;s['high_challenge']=s['version']
        return {**c,'confirmation_id':None,'requires_high_value_confirmation':True,'message':'Order above ₹2,000. Ask for explicit additional approval, then preview again.'}
    key=secrets.token_urlsafe(32)
    s['confirm']={'hash':digest(key),'version':s['version'],'expires':time.time()+300,'high':bool(high_value_acknowledged)}
    return {**c,'confirmation_id':key,'expires_in_seconds':300,'requires_high_value_confirmation':False}
def place(s,confirmation_id):
    c=check_cart(s); k=s['confirm']
    if not k or not confirmation_id or not hmac.compare_digest(k['hash'],digest(confirmation_id)) or k['version']!=s['version'] or k['expires']<=time.time():fail('Invalid, expired or used confirmation ID')
    if not c['items'] or (c['total']>2000 and not k['high']):fail('Additional confirmation required')
    oid='O'+secrets.token_hex(8); o={**c,'order_id':oid,'status':'PLACED','placed_at':time.time(),'address':s['profile']['address']}
    s['orders'][oid]=o;s['cart']={};s.pop('invite',None);changed(s);return o
STATUSES=['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED']
def track(s,order_id):
    o=s['orders'].get(order_id)
    if not o:fail('Order not found')
    if o['status']!='CANCELLED':o['status']=STATUSES[min(4,int((time.time()-o['placed_at'])/float(os.getenv('STATUS_INTERVAL','15'))))]
    return o
def cancel(s,order_id):
    o=track(s,order_id)
    if o['status'] not in ('PLACED','ACCEPTED'):fail('Order can no longer be cancelled')
    o['status']='CANCELLED';return o
