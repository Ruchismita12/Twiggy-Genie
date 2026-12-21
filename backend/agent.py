"""Genie: optional Gemini structured intent extraction; deterministic execution over real MCP."""
import os,re,json, httpx
from typing import TypedDict
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from . import commerce as c

class Plan(TypedDict,total=False):
    text:str
    query:str
    cuisine:str
    quantity:int
    budget:int
    eta:int
    spice:int
    clarify:bool

def parse(text):
    t=text.lower(); p={}
    m=re.search(r'(?:under|below|within|budget(?: of)?|₹|rs\.?)[ ]*([0-9,]+)',t)
    if not m:m=re.search(r'(\d+)\s*(?:rupees?\s*)?ke andar',t)
    if m:p['budget']=int(m.group(1).replace(',',''))
    m=re.search(r'(\d+)\s*(?:minutes|min\b)',t)
    if m:p['eta']=int(m.group(1))
    if 'spicy' in t or 'teekha' in t or 'tikha' in t:p['spice']=4
    for word in ['chicken biryani','paneer biryani','prawn curry','egg fried rice','masala dosa','paneer','pizza','biryani','idli','noodles','dal makhani','khichdi','dosa','salad','burger','chicken']:
        if word in t:p['query']=word;break
    if 'chinese' in t:p['cuisine']='Chinese'
    if 'dessert' in t:p['cuisine']='Desserts'
    if 'for two' in t or 'make it two' in t or 'do kar' in t:p['quantity']=2
    edit_qty=re.search(r'make it (\d+|one|three|four|five)',t)
    if edit_qty:p['quantity']={'one':1,'three':3,'four':4,'five':5}.get(edit_qty.group(1),int(edit_qty.group(1)) if edit_qty.group(1).isdigit() else 1)
    m=re.search(r'\b(\d+)\s+(?:paneer|chicken|biryani|dosa|idli)',t)
    if m:p['quantity']=int(m.group(1))
    if t.strip(' .!?') in ('something nice','anything','food','order food','hi','hello','hey','kuch acha'):p['clarify']=True
    return p

async def plan(text):
    p=parse(text)
    if not os.getenv('GEMINI_API_KEY'):return {'quantity':1,**p}
    try:
        from langgraph.graph import StateGraph,START,END
        from langchain_google_genai import ChatGoogleGenerativeAI
        from pydantic import BaseModel,Field
        class Intent(BaseModel):
            query:str|None=None
            cuisine:str|None=None
            quantity:int=Field(default=1,ge=1,le=100)
            budget:int|None=None
            eta:int|None=None
            spice:int|None=None
            clarify:bool=False
        async def node(s):
            model=ChatGoogleGenerativeAI(model=os.getenv('GEMINI_MODEL','gemini-2.5-flash-lite'),google_api_key=os.environ['GEMINI_API_KEY'],temperature=0).with_structured_output(Intent)
            x=await model.ainvoke([('system','Extract food order intent only. Do not authorize orders, change profile, invent constraints or choose IDs. For vague requests clarify. Output fields for explicitly stated constraints.'),('human',s['text'])])
            return {**x.model_dump(exclude_none=True),'text':s['text']}
        g=StateGraph(Plan);g.add_node('parse',node);g.add_edge(START,'parse');g.add_edge('parse',END)
        a=await g.compile().ainvoke({'text':text})
        return {'quantity':1,**a,**p} # explicit local constraints win
    except Exception:return {'quantity':1,**p}

async def run(token,text,base_url,emit=None):
    t=text.lower().strip(); trace=[]
    async with httpx.AsyncClient(headers={'Authorization':'Bearer '+token},timeout=30,trust_env=False) as client, streamable_http_client(base_url,http_client=client) as (read,write,_):
      async with ClientSession(read,write) as session:
        await session.initialize()
        async def tool(name,**args):
            trace.append({'tool':name,'args':args})
            if emit: await emit({'type':'tool','tool':name,'args':{k:v for k,v in args.items() if k!='confirmation_id'}})
            result=await session.call_tool(name,args)
            payload=result.structuredContent or json.loads(result.content[0].text)
            if not payload.get('ok'):raise c.RuleError(payload.get('error','Tool failed'))
            return payload['data']
        async def finish(message,kind='message',**extra):
            return {'message':message,'kind':kind,'trace':trace,**extra}
        try:
            with c.state(token) as s:
                chat=dict(s['chat']); profile=dict(s['profile']); prior_limits=dict(s.get('limits',{}))
                recent=list(s['orders'].values())
            if t in ('yes','yes please','confirm','place order','yes, place the order','haan','ha','हाँ','confirm order'):
                if not chat.get('pending'):return await finish('There is no pending preview. What would you like to order?','clarify')
                if chat['pending']=='high':
                    pv=await tool('preview_order',high_value_acknowledged=True)
                    with c.state(token) as s:s['chat']={'pending':pv['confirmation_id']}
                    return await finish(f"Final total ₹{pv['total']}. Please confirm again to place it.",'preview',cart=pv)
                order=await tool('place_order',confirmation_id=chat['pending'])
                with c.state(token) as s:s['chat']={}
                return await finish('Order placed! Track it live in your cart panel.','ordered',order=order)
            if t in ('no','no thanks','cancel','nahi'):
                with c.state(token) as s:s['chat']={};s['confirm']=None
                return await finish('No order placed. Your cart is still available.','refused')
            if 'track' in t or 'where is my order' in t:
                if not recent:return await finish('No orders yet.','clarify')
                o=await tool('track_order',order_id=recent[-1]['order_id']);return await finish('Your order is '+o['status'].replace('_',' ').lower()+'.','tracking',order=o)
            if 'cancel order' in t:
                if not recent:return await finish('No orders yet.','clarify')
                o=await tool('cancel_order',order_id=recent[-1]['order_id']);return await finish('Your order is cancelled.','cancelled',order=o)
            p=await plan(text)
            current=await tool('view_cart')
            with c.state(token) as s:s['chat']={};s['confirm']=None
            if p.get('clarify'):return await finish('What cuisine or type of food are you craving?','clarify')
            restaurant_note=''
            is_edit='make it' in t or 'do kar' in t or 'swap' in t or 'less spicy' in t
            if is_edit and not current['items']:return await finish('Which dish would you like to change?','clarify')
            if 'make it' in t or 'do kar' in t:
                if len(current['items'])!=1:return await finish('Which cart item should I change?','clarify')
                await tool('update_cart_item',dish_id=current['items'][0]['id'],quantity=p['quantity'])
            else:
                budget=p.get('budget',prior_limits.get('budget',profile['budget']) if is_edit else profile['budget']); quantity=current['items'][0]['quantity'] if is_edit else p['quantity']
                if budget>profile['budget']:return await finish(f"Your saved budget is ₹{profile['budget']}. Please update it explicitly in your profile before ordering above it.",'clarify')
                allergies=[]
                for a,words in {'peanut':['peanut','groundnut'],'dairy':['dairy','milk'],'gluten':['gluten'],'soy':['soy'],'egg':['egg'],'shellfish':['shellfish'],'tree_nut':['tree nut','nuts']}.items():
                    if any(w in t for w in words) and any(w in t for w in ['no ','without','free','allergic','bina']):allergies.append(a)
                diet='jain' if 'jain' in t else 'veg' if ('vegetarian' in t or re.search(r'\bveg\b',t)) and not re.search(r'non[- ]?veg',t) else None
                limits={'budget':budget,'allergens':list(set(allergies)|set(prior_limits.get('allergens',[]) if is_edit else []))}
                if is_edit and prior_limits.get('diet'):limits['diet']=prior_limits['diet']
                if is_edit and prior_limits.get('max_eta'):limits['max_eta']=prior_limits['max_eta']
                if diet:limits['diet']=diet
                if p.get('eta'):limits['max_eta']=p['eta']
                with c.state(token) as s:s['limits']=limits
                if quantity>=10:
                    return await finish('This large order may exceed ₹2,000 and your saved budget. What total budget do you approve?','clarify_high')
                q=p.get('query'); restaurant_note=''
                requested=re.search(r'from (.+?)(?:,|$)',text,re.I)
                restaurant_id=None
                if requested:
                    name=requested.group(1).strip()
                    matches=[r for r in c.R.values() if name.lower() in r['name'].lower() and r['city']==profile['city'] and r['is_open']]
                    if matches:restaurant_id=matches[0]['id']
                    else:restaurant_note=f'I could not find {name} open in your city. Here is a safe alternative: '
                if 'usual' in t and recent:q=recent[-1]['items'][0]['name']
                if 'prawn' in t and 'shellfish' in profile['allergens'] or 'egg fried rice' in t and 'egg' in profile['allergens']:
                    return await finish('That dish conflicts with your recorded allergy. Would you like a compatible alternative?','refused')
                args={'max_price':budget//max(1,quantity),'limit':100}
                if is_edit and 'less spicy' in t:q=None
                if q:args['query']=q
                if restaurant_id:args['restaurant_id']=restaurant_id
                if p.get('cuisine'):args['cuisine']=p['cuisine']
                if limits.get('max_eta'):args['max_eta_minutes']=limits['max_eta']
                if p.get('spice') and 'less spicy' not in t:args['spice_level']=p['spice']
                if is_edit and 'less spicy' in t:args['restaurant_id']=current['items'][0]['restaurant_id']
                await tool('search_restaurants',max_price=args['max_price'],max_eta_minutes=args.get('max_eta_minutes'),cuisine=args.get('cuisine'),query=q)
                dishes=await tool('get_menu',**args)
                if not dishes and p.get('cuisine')=='Desserts':
                    # Some dessert dishes are served by restaurants with other cuisine labels.
                    fallback={k:v for k,v in args.items() if k!='cuisine'}
                    for name in ('Chocolate Brownie','Fruit Custard','Gulab Jamun','Rasmalai'):
                        dishes.extend(await tool('get_menu',**{**fallback,'query':name}))
                if is_edit and 'less spicy' in t:dishes=[d for d in dishes if d['spice_level']<current['items'][0]['spice_level'] and d['id']!=current['items'][0]['id']]
                if not dishes:return await finish('I couldn’t find a dish matching all your constraints. Would you like to change cuisine or budget?','refused')
                d=dishes[0]
                await tool('add_to_cart',dish_id=d['id'],quantity=quantity,replace=bool(current['items']))
            pv=await tool('preview_order')
            with c.state(token) as s:s['chat']={'pending':'high' if pv['requires_high_value_confirmation'] else pv['confirmation_id']}
            summary=', '.join(f"{x['quantity']} × {x['name']}" for x in pv['items'])
            return await finish((restaurant_note if not is_edit else '')+f"{summary} from {pv['items'][0]['restaurant_name']}. Total ₹{pv['total']}, ETA {pv['eta_minutes']} minutes. "+('This exceeds ₹2,000. Do you approve the extra spend?' if pv['requires_high_value_confirmation'] else 'Shall I place the order? Reply yes to confirm.'),'preview',cart=pv)
        except c.RuleError as e:return await finish(str(e),'refused')
