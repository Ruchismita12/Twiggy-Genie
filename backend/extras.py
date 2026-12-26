"""Guest cart capabilities and opt-in, city-level meal recommendations."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import secrets
import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from . import commerce as c


class GuestRequest(BaseModel):
    link: str = Field(min_length=32, max_length=128)
    query: str = Field(default='', max_length=100)
    restaurant_id: str | None = None
    dish_id: str | None = None
    remove_dish_id: str | None = None
    set_dish_quantity: int | None = Field(default=None, ge=0, le=100)
    quantity: int = Field(default=1, ge=1, le=10)


def group_cart(body):
    with c.state(None, invite=body.link) as s:
        if body.remove_dish_id:
            if body.remove_dish_id in s['cart']:
                c.update(s,body.remove_dish_id,s['cart'][body.remove_dish_id]-1)
                s['chat']={}
        elif body.set_dish_quantity is not None and body.dish_id:
            if body.dish_id in s['cart']:
                c.update(s,body.dish_id,body.set_dish_quantity)
                s['chat']={}
        elif body.dish_id:
            c.add(s,body.dish_id,body.quantity)
            s['chat']={}
        cart=c.cart(s)
        restaurants=[{'id':r['id'],'name':r['name'],'cuisine':r['cuisine'],'rating':r['rating']}
                     for r in c.R.values() if r['city']==s['profile']['city'] and r['is_open']]
        menu=c.menu(s,restaurant_id=body.restaurant_id,query=body.query.strip() or None,
                    max_price=cart['budget']-cart['total'],limit=50,
                    max_eta_minutes=s['limits'].get('max_eta'))
        public=lambda item: {k:item[k] for k in ('id','name','restaurant_name','price','allergens','veg_type')}
        return {'city':s['profile']['city'], 'restaurants':restaurants,'total':cart['total'],
                'items':[{**public(item),'quantity':item['quantity']} for item in cart['items']],
                'menu':[public(d) for d in menu]}


def local_hour():
    return datetime.now(timezone(timedelta(hours=5,minutes=30))).hour


def suggestions(s,hour,weather=None):
    if 5<=hour<11:
        label,foods='Breakfast',('idli','dosa','upma','paratha')
    elif 11<=hour<16:
        label,foods='Lunch',('thali','biryani','rice','salad')
    elif 16<=hour<19:
        label,foods='Evening snack',('chaat','puri','pav','roll')
    else:
        label,foods='Dinner',('dal','khichdi','biryani','paneer')
    if weather and weather['precipitation']>0:
        label,foods='Rainy weather',('dal','khichdi','dosa','paratha')
    elif weather and weather['temperature_2m']>=32:
        label,foods='Hot weather',('salad','custard','bowl')
    orders=[o for o in s['orders'].values() if o['status']!='CANCELLED']
    counts=Counter(i['id'] for order in orders for i in order['items'])
    remaining=c.cap(s)-c.cart(s)['total']
    rows=c.menu(s,max_price=remaining,limit=3000,max_eta_minutes=s['limits'].get('max_eta'))
    def rank(d):
        return (any(w in d['name'].lower() for w in foods),counts[d['id']],d['rating'],-d['price'])
    choices=[]
    seen=set()
    for d in sorted(rows,key=rank,reverse=True):
        base=d['name'].split(' (')[0]
        if base in seen: continue
        seen.add(base)
        choices.append({**d,'previously_ordered':bool(counts[d['id']])})
        if len(choices)==3:break
    return {'label':label,'weather':weather,'items':choices}


def city_weather(city):
    lat,lng=c.CENTERS[city]
    try:
        r=httpx.get('https://api.open-meteo.com/v1/forecast',timeout=3,
                    params={'latitude':lat,'longitude':lng,'current':'temperature_2m,precipitation'})
        current=r.raise_for_status().json()['current']
        return {key:float(current[key]) for key in ('temperature_2m','precipitation')}
    except (httpx.HTTPError,KeyError,ValueError,TypeError):
        return None


def routes(auth):
    router=APIRouter(prefix='/api')

    @router.post('/group/create')
    def create(token=Depends(auth)):
        link=secrets.token_urlsafe(32)
        with c.state(token,issue=link) as s:
            return {'link':link,'expires':s['invite']['expires']}

    @router.post('/group/close')
    def close(token=Depends(auth)):
        with c.state(token) as s:
            s.pop('invite',None)
        return {'closed':True}

    @router.post('/group/cart')
    def guest(body:GuestRequest):
        return group_cart(body)

    @router.get('/suggestions')
    def recommend(weather:bool=False,token=Depends(auth)):
        current=None
        if weather:
            with c.state(token) as s:
                city=s['profile']['city']
            current=city_weather(city)
        with c.state(token) as s:
            return suggestions(s,local_hour(),current)

    return router
