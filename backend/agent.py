"""Genie: optional Gemini structured intent extraction; deterministic execution over real MCP."""
import os,re,json, httpx
from typing import TypedDict
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from . import commerce as c
from . import food

FOODS = food.terms(c.D.values())
CUISINES = {r['cuisine'] for r in c.R.values()} - {'Biryani', 'Desserts'}

class Plan(TypedDict,total=False):
    text:str
    query:str
    cuisine:str
    quantity:int
    budget:int
    eta:int
    spice:int
    clarify:bool

ADD_PREFIX=re.compile(r'^\s*(?:(?:now|please)\s+)*add\s+',re.I)

def preview_line(text, dish_id=None, state=None):
    """Resolve a copied single-item preview without dropping its variant or restaurant."""
    text=ADD_PREFIX.sub('',text)
    text=re.sub(r'\s+to\s+(?:it|(?:my |the )?cart)[.!?]*\s*$','',text,flags=re.I)
    match=re.fullmatch(r'\s*(\d{1,3})\s*[×x]\s+(.+?)\s+from\s+(.+?)[.!?]*\s*',text,re.I)
    if not match:return None
    count,name,restaurant=match.groups()
    choices=[d for d in c.D.values() if d['name'].casefold()==name.casefold()
             and c.R[d['restaurant_id']]['name'].casefold()==restaurant.casefold()]
    if dish_id is not None:
        choices=[d for d in choices if d['id']==dish_id]
    elif len(choices)>1 and state is not None:
        eligible=[]
        for dish in choices:
            try:
                c.validate(dish,state)
            except c.RuleError:
                continue
            eligible.append(dish)
        choices=sorted(eligible,key=lambda d:(d['price'],-d['rating'],d['id']))[:1]
    return int(count),choices[0] if len(choices)==1 else None

def quantity_edit(text):
    text=text.lower().strip()
    more=re.fullmatch(r'(?:please )?(?:add|increase)\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+more(?:\s+(?:of\s+)?[a-z][a-z0-9 ()-]*?)?(?:\s+to\s+(?:it|this|that|my cart|the cart))?[.!?]*',text)
    if more:
        value=more.group(1)
        words='zero one two three four five six seven eight nine ten'.split()
        return True,int(value) if value.isdigit() else words.index(value)
    match=re.fullmatch(
        r'(?:please )?(add|make it|set quantity to|increase (?:it|quantity) by)\s+'
        r'(\d{1,4}|one|two|three|four|five|six|seven|eight|nine|ten)'
        r'(?: more| extra)?(?: items?| portions?| plates?| servings?| of these|(?:\s+)?(?:veg\s+)?(?:manchurian|paneer|biryani|biriyani|dosa|idli|vada|chilli paneer))?'
        r'(?: for this| of this| to (?:my |the )?cart| in total| total| please)*[.!?]*',
        text.lower().strip())
    if not match:return None
    verb,value=match.groups()
    words='zero one two three four five six seven eight nine ten'.split()
    count=int(value) if value.isdigit() else words.index(value)
    relative=(verb=='add' or verb.startswith('increase')) and 'total' not in text.lower()
    return relative,count

def requested_quantity(text,current_quantity):
    edit=quantity_edit(text)
    if not edit:return None
    relative,amount=edit
    return current_quantity+amount if relative else amount

def multi_dish_request(text,state):
    normalized=text.lower().strip(' .!?')
    normalized=re.sub(r'^(?:one\s+)?add\s+(?=one\s|1\s)','',normalized)
    parts=re.findall(r'\b(?:one|1)\s+(.+?)(?=\s+(?:one|1)\s+|$)',normalized)
    if len(parts)<2:return None
    resolved=[]
    for phrase in parts:
        phrase=phrase.strip().removesuffix(' and').strip()
        matches=[]
        for d in c.D.values():
            if not food.matches(d['name'],phrase):continue
            try:c.validate(d,state)
            except c.RuleError:continue
            matches.append(d)
        if not matches:return None
        # Prefer the narrowest dish-name match, then its lowest-priced eligible variant.
        dish_name=max((food.dish_name(d['name']) for d in matches),key=len)
        options=[d for d in matches if food.dish_name(d['name'])==dish_name]
        resolved.append(min(options,key=lambda d:(d['price'],d['id'])))
    return resolved

def parse(text):
    t=re.sub(r'\bbiriyani\b','biryani',text.lower()); p={}
    t=re.sub(r'\b(?:rupaye|rupay|rs)\s+(?:ke|se)\s+(?:andar|kam)','rupees ke andar',t)
    t=re.sub(r'\b(?:meetha|mithai)\b','dessert',t)
    t=re.sub(r'\b(?:teekhi|tikhi|mirch wala|chatpata)\b','spicy',t)
    price_text=re.sub(r'\b\d+\s*(?:minutes?|mins?)\b','',t)
    m=re.search(r'(?:under|below|within|budget(?: of)?|₹|rs\.?)\s*(\d[\d,]*)',price_text)
    if not m:m=re.search(r'(\d+)\s*(?:rupees?\s*)?ke andar',t)
    if m and not re.match(r'\s*(?:minutes?|mins?)\b',t[m.end(1):]):
        p['budget']=int(m.group(1).replace(',',''))
    m=re.search(r'(\d+)\s*(?:minutes?|mins?)\b',t)
    if m:p['eta']=int(m.group(1))
    if 'spicy' in t or 'teekha' in t or 'tikha' in t:p['spice']=4
    words = ' ' + food.normalize(re.sub(r'\b(?:without|no|allergic to)\s+(?:peanuts?|egg|fish|chicken)\b','',t)) + ' '
    for phrase in FOODS:
        if f' {phrase} ' in words:
            p['query']=phrase
            break
    if ' dessert ' in words and 'query' not in p:
        p['query']='dessert'
    for cuisine in sorted(CUISINES):
        if f' {cuisine.lower()} ' in words:
            p['cuisine']=cuisine
            break
    if 'for two' in t or 'make it two' in t or 'do kar' in t:p['quantity']=2
    edit_qty=re.search(r'make it (\d+|one|three|four|five)',t)
    if edit_qty:p['quantity']={'one':1,'three':3,'four':4,'five':5}.get(edit_qty.group(1),int(edit_qty.group(1)) if edit_qty.group(1).isdigit() else 1)
    m=re.search(r'\b(\d+)\s+(?:paneer|chicken|biryani|dosa|idli)',t)
    if m:p['quantity']=int(m.group(1))
    if t.strip(' .!?') in ('something nice','anything','food','order food','hi','hello','hey','kuch acha'):p['clarify']=True
    return p

def provider():
    if os.getenv('GEMINI_API_KEY','').strip(): return 'gemini-enabled'
    if os.getenv('GROQ_API_KEY','').strip(): return 'groq-enabled'
    return 'deterministic fallback'

def named_addition(text):
    match=re.fullmatch(
        r'(?:(?:can|could) you )?(?:please )?(?:also |now )?add\s+'
        r'(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten)\s+'
        r'(.+?)(?: to (?:it|my cart|the cart))?[.!?]*',text.lower().strip())
    if not match:return None
    value,dish=match.groups()
    dish=dish.replace('biriyani','biryani')
    if dish not in FOODS:
        dish=dish.removesuffix('s')
        if dish not in FOODS:return None
    count=int(value) if value.isdigit() else 'zero one two three four five six seven eight nine ten'.split().index(value)
    return {'quantity':count,'query':dish}

async def plan(text):
    p=parse(text)
    if re.search(r'\b(?:mujhe|kuch|chahiye|bina|teekha|tikha|mithai|rupaye)\b',text,re.I) and (p.get('query') or p.get('spice')):
        return {'quantity':1,**p}
    if re.fullmatch(r'something spicy under\s*₹?\s*\d+ in \d+ (?:mins?|minutes?)[.!]?', text.strip(), re.I):
        return {'quantity':1,**p}
    if provider() == 'deterministic fallback':return {'quantity':1,**p}
    try:
        from langgraph.graph import StateGraph,START,END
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
            if provider() == 'groq-enabled':
                prompt = ('Extract explicitly requested food constraints as JSON. '
                          'Never authorize orders, change profiles or choose IDs. Omit unknown fields. '
                          'Schema: ' + json.dumps(Intent.model_json_schema()))
                async with httpx.AsyncClient(timeout=15) as client:
                    response = await client.post('https://api.groq.com/openai/v1/chat/completions',
                        headers={'Authorization':'Bearer '+os.environ['GROQ_API_KEY']},
                        json={'model':os.getenv('GROQ_MODEL','openai/gpt-oss-20b'),
                              'messages':[{'role':'system','content':prompt},{'role':'user','content':s['text']}],
                              'temperature':0,'response_format':{'type':'json_object'}})
                    response.raise_for_status()
                    x = Intent.model_validate_json(response.json()['choices'][0]['message']['content'])
                    return {**x.model_dump(exclude_none=True),'text':s['text']}
            from langchain_google_genai import ChatGoogleGenerativeAI
            model=ChatGoogleGenerativeAI(model=os.getenv('GEMINI_MODEL','gemini-2.5-flash-lite'),google_api_key=os.environ['GEMINI_API_KEY'],temperature=0).with_structured_output(Intent)
            x=await model.ainvoke([('system','Extract food order intent only. Do not authorize orders, change profile, invent constraints or choose IDs. For vague requests clarify. Output fields for explicitly stated constraints.'),('human',s['text'])])
            return {**x.model_dump(exclude_none=True),'text':s['text']}
        g=StateGraph(Plan);g.add_node('parse',node);g.add_edge(START,'parse');g.add_edge('parse',END)
        import asyncio
        a=await asyncio.wait_for(g.compile().ainvoke({'text':text}),timeout=12)
        if p.get('query') or p.get('cuisine'):
            a.pop('cuisine',None)
            a.pop('query',None)
            a.pop('clarify',None)
        return {'quantity':1,**a,**p} # explicit local constraints win
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning('%s unavailable (%s), using local parser', provider(), type(exc).__name__)
        return {'quantity':1,**p}

def hindi_breakfast(text):
    words={'एक':'1','दो':'2','तीन':'3','इडली':'idli','इड्ली':'idli','डोसा':'dosa','दोसा':'dosa','और':'and'}
    phrase=' '.join(words.get(w,w) for w in text.strip(' ।.!?').split())
    if re.fullmatch(r'(?:1 |१ )?idli dosa',phrase):
        return 'ask'
    if re.fullmatch(r'(?:1 |१ )?idli and (?:1 |१ )?dosa',phrase):
        return 'both'
    item=re.fullmatch(r'(?:सिर्फ |केवल )?([1-9१-९])?\s*(idli|dosa)',phrase)
    if item and phrase!=text:
        return f"add {int(item[1] or 1)} {item[2]}"

async def run(token,text,base_url,emit=None,dish_id=None):
    t=text.lower().strip(); trace=[]
    t=re.sub(r'\b(?:moongfali|mungfali)\b','peanut',t)
    t=re.sub(r'\b(?:doodh|dudh)\b','milk',t)
    t=re.sub(r'\b(?:anda|ande)\b','egg',t)
    t=re.sub(r'\b(?:shakahari|shaakahari)\b','vegetarian',t)
    t=re.sub(r'\bke bina\b','bina',t)
    if t in ('haan kar do','haan order kar do','confirm kar do','yes, confirm my order.'):
        t='yes'
    if t in ('mera order kahan hai','mera order kaha hai','order kahan hai'):
        t='track my order'
    async with httpx.AsyncClient(headers={'Authorization':'Bearer '+token},timeout=30,trust_env=False) as client, streamable_http_client(base_url,http_client=client) as (read,write,_):
      async with ClientSession(read,write) as session:
        await session.initialize()
        async def tool(name,**args):
            trace.append({'tool':name,'args':args})
            if emit: await emit({'type':'tool','tool':name,'args':{k:v for k,v in args.items() if k!='confirmation_id'}})
            result=await session.call_tool(name,args)
            if result.isError:
                raise c.RuleError('I could not complete the '+name.replace('_',' ')+' step. Please check your cart before retrying.')
            payload=result.structuredContent or json.loads(result.content[0].text)
            if not payload.get('ok'):raise c.RuleError(payload.get('error','Tool failed'))
            return payload['data']
        async def finish(message,kind='message',**extra):
            return {'message':message,'kind':kind,'trace':trace,**extra}
        async def renew_preview(review=False):
            # Never carry approval from an old preview over to a new cart.
            try:
                pv=await tool('preview_order')
            except c.RuleError as exc:
                if str(exc)!='Cart is empty':raise
                with c.state(token) as s:s['chat']={}
                return await finish('There is no cart to confirm. Check your orders before ordering again.','clarify')
            high=pv['requires_high_value_confirmation']
            with c.state(token) as s:
                s['chat']={'pending':'high' if high else pv['confirmation_id']}
            items=', '.join(f"{x['quantity']} × {x['name']} from {x['restaurant_name']}" for x in pv['items'])
            question='Do you approve spending over ₹2,000?' if high else 'Reply yes to confirm this new preview.'
            lead='' if review else 'The previous preview is no longer valid. I haven’t placed a new order. '
            return await finish(lead+
                                f"{items}. Total ₹{pv['total']}, ETA {pv['eta_minutes']} minutes. {question}",
                                'preview',cart=pv)
        try:
            if t in ('review cart','preview order','show my cart','show my cart.'):
                return await renew_preview(review=True)
            with c.state(token) as s:
                chat=dict(s['chat']); profile=dict(s['profile']); prior_limits=dict(s.get('limits',{}))
                recent=list(s['orders'].values())
                history=s.get('history',[])[s.get('history_start',0):]
            breakfast=hindi_breakfast(t) if dish_id is None else None
            if breakfast=='ask':
                with c.state(token) as s:
                    s['confirm']=None
                    s['chat']={'breakfast_version':s['version']}
                return await finish('क्या आपको एक इडली और एक डोसा दोनों चाहिए? “हाँ” कहें या “सिर्फ इडली” या “सिर्फ डोसा” चुनें।','clarify')
            if 'breakfast_version' in chat and t.strip(' ।.!?') in ('हाँ','हां','haan','yes','दोनों','both','हाँ दोनों','हां दोनों'):
                breakfast='both'
            if breakfast=='both':
                current=await tool('view_cart')
                ids=[]
                for query in ('idli','dosa'):
                    rows=await tool('get_menu',query=query,max_eta_minutes=prior_limits.get('max_eta'),limit=300)
                    choices=[d for d in rows if food.matches(d['name'],query)]
                    if not choices:
                        return await finish(f"{'इडली' if query=='idli' else 'डोसा'} आपकी पसंद के अनुसार उपलब्ध नहीं है। कार्ट में कोई बदलाव नहीं हुआ।",'clarify')
                    ids.append(min(choices,key=lambda d:d['price'])['id'])
                with c.state(token) as s:
                    if s['version']!=current['version'] or s['version']!=chat.get('breakfast_version',s['version']):
                        return await finish('आपका कार्ट बदल गया है। कृपया इसे जाँचें।','clarify')
                    s['chat']={}
                    s['confirm']=None
                    total=current['total']+sum(c.D[i]['price'] for i in ids)
                    if total>c.cap(s):
                        if total>profile['budget']:
                            s['chat']={'budget_request':dict(version=s['version'],total=total,ids=ids,limits=prior_limits)}
                            return await finish(f"कुल ₹{total} होंगे। My preferences में बजट कम से कम ₹{total} करके सेव करें। दोनों आइटम अपने आप जुड़ जाएँगे।",'clarify')
                        return await finish(f"कुल ₹{total} होंगे। कृपया इस कार्ट का बजट बढ़ाएँ।",'clarify')
                    candidate={**s,'cart':dict(s['cart'])}
                    for did in ids:c.add(candidate,did)
                    pv=c.preview(candidate)
                    s.update(candidate)
                    high=pv['requires_high_value_confirmation']
                    s['chat']={'pending':'high' if high else pv['confirmation_id']}
                summary=', '.join(f"{i['quantity']} × {i['name']}" for i in pv['items'])
                question='क्या आप ₹2,000 से अधिक खर्च की अनुमति देते हैं?' if high else 'क्या मैं ऑर्डर करूँ?'
                return await finish(f"कार्ट जाँचें। {summary}। कुल ₹{pv['total']}, समय {pv['eta_minutes']} मिनट। {question}",'preview',cart=pv)
            if breakfast:t=breakfast
            if t in ('yes','yes please','confirm','place order','yes, place the order','haan','ha','हाँ','confirm order'):
                if not chat.get('pending'):return await finish('There is no pending preview. What would you like to order?','clarify')
                if chat['pending']=='high':
                    pv=await tool('preview_order',high_value_acknowledged=True)
                    with c.state(token) as s:s['chat']={'pending':pv['confirmation_id']}
                    return await finish(f"Final total ₹{pv['total']}. Please confirm again to place it.",'preview',cart=pv)
                try:
                    order=await tool('place_order',confirmation_id=chat['pending'])
                except c.RuleError as exc:
                    if str(exc)!='Invalid, expired or used confirmation ID':
                        raise
                    return await renew_preview()
                with c.state(token) as s:s['chat']={}
                return await finish('Order placed! Track it in Orders.','ordered',order=order)
            if t in ('no','no thanks','cancel','nahi'):
                with c.state(token) as s:s['chat']={};s['confirm']=None
                return await finish('No order placed. Your cart is still available.','refused')
            if 'track' in t or 'where is my order' in t:
                if not recent:return await finish('No orders yet.','clarify')
                o=await tool('track_order',order_id=recent[-1]['order_id']);return await finish('Your order is '+o['status'].replace('_',' ').lower()+'.','tracking',order=o)
            if 'cancel order' in t:
                if not recent:return await finish('No orders yet.','clarify')
                o=await tool('cancel_order',order_id=recent[-1]['order_id']);return await finish('Your order is cancelled.','cancelled',order=o)
            if t in ('do kar do','do kar dena','do kar','quantity do kar do'):
                t='make it two'
            edit=quantity_edit(t)
            context={'profile':profile,'limits':prior_limits}
            copied=preview_line(text,dish_id,context)
            if dish_id is not None and (not copied or not copied[1]):
                return await finish('This suggestion no longer matches the menu. Please refresh your suggestions.','clarify')
            addition=named_addition(t)
            if addition and not edit and not copied:
                p=addition
            else:
                p={'quantity':edit[1]} if edit else {'quantity':copied[0]} if copied else await plan(t)
            current=await tool('view_cart')
            multi=multi_dish_request(t,{'profile':profile,'limits':prior_limits,'cart':current.get('items',[])})
            if multi:
                total=current['total']+sum(d['price'] for d in multi)
                if total>profile['budget']:
                    return await finish(f"Those items would bring your cart to ₹{total}. Your saved budget is ₹{profile['budget']}. Update My preferences to at least ₹{total}, then I can add them together for review.",'clarify')
                with c.state(token) as s:
                    candidate={**s,'cart':dict(s['cart'])}
                    try:
                        for d in multi:c.add(candidate,d['id'])
                    except c.RuleError as exc:return await finish(str(exc),'refused')
                    s.update(candidate)
                pv=await tool('preview_order')
                with c.state(token) as s:s['chat']={'pending':pv['confirmation_id']}
                summary=', '.join(f"{i['quantity']} × {i['name']}" for i in pv['items'])
                return await finish(f"Please review your cart. {summary}. Total ₹{pv['total']}, ETA {pv['eta_minutes']} minutes. Shall I place the order?",'preview',cart=pv)
            if edit and edit[0] and len(current['items'])==1 and re.search(r'\b(?:chilli|chili) paneer\b',t,re.I):
                edit=(True,edit[1])
            def defer_cart(total,dish_id,count,limits,*,update=False,replace=False):
                if total<=profile['budget'] or total>100000:
                    return c.budget_hint(total,profile['budget'])
                with c.state(token) as s:
                    if s['version']!=current['version'] or s['profile']!=profile:
                        return 'Your cart or preferences changed. Please review your cart.'
                    s['chat']={'budget_request':dict(version=s['version'],total=total,dish_id=dish_id,
                        quantity=count,limits=limits,update=update,replace=replace)}
                return (f"Open My preferences and save a budget of at least ₹{total}. "
                        "I’ll update your cart automatically for review.")
            with c.state(token) as s:s['chat']={};s['confirm']=None
            if p.get('clarify'):return await finish('What cuisine or type of food are you craving?','clarify')
            if p.get('query')=='chicken biryani' and profile['diet']!='nonveg':
                return await finish(f"Chicken biryani conflicts with your saved {profile['diet']} diet. Would you like another dish that fits your preferences?",'refused')
            restaurant_note=''
            is_edit=bool(edit) or 'make it' in t or 'do kar' in t or 'swap' in t or 'less spicy' in t
            if edit and not current['items']:
                for message in reversed(history):
                    if message['role']!='genie':continue
                    if 'place_order' in message['tools']:break
                    if 'preview_order' in message['tools']:
                        previous=preview_line(message['text'].split('. Total ')[0],state=context)
                        if previous and previous[1]:
                            copied=(edit[1],previous[1])
                        break
            if copied:
                count,dish=copied
                if not dish or not 1<=count<=100:
                    return await finish('I could not match that exact dish and restaurant. Please check the name and quantity.','clarify')
                existing=next((x for x in current['items'] if x['id']==dish['id']),None)
                if existing and ADD_PREFIX.match(text) and not edit:
                    count+=existing['quantity']
                    if count>100:
                        return await finish('The maximum is 100 portions per dish. Your cart is unchanged.','clarify')
                total=current['total']-(existing['line_total'] if existing else 0)+count*dish['price']
                budget=profile['budget']
                if total>budget:
                    return await finish(f"The cart would total ₹{total}. "+defer_cart(total,dish['id'],count,prior_limits,update=bool(existing)),'clarify')
                if existing:
                    await tool('update_cart_item',dish_id=dish['id'],quantity=count)
                else:
                    await tool('add_to_cart',dish_id=dish['id'],quantity=count)
            elif is_edit and not current['items']:
                return await finish('Your cart is empty. Please send the quantity, dish name and restaurant from your preview.','clarify')
            elif edit or 'make it' in t or 'do kar' in t:
                if len(current['items'])!=1:
                    mentioned=[x for x in current['items'] if food.matches(t,food.dish_name(x['name']))]
                    if len(mentioned)!=1:return await finish('Which cart item should I change?','clarify')
                    item=mentioned[0]
                else:item=current['items'][0]
                relative=bool(edit and edit[0])
                count=requested_quantity(t,item['quantity'])
                if p['quantity']<1 or count>100:
                    return await finish('Choose a total quantity between 1 and 100. Your cart is unchanged.','clarify')
                price=item['line_total']//item['quantity']
                budget=profile['budget']
                if count*price>budget:
                    alternative=(f" If you meant {p['quantity']} total, that would cost ₹{p['quantity']*price}."
                                 if relative and p['quantity']>1 else '')
                    return await finish(f"You have {item['quantity']} × {item['name']} at ₹{price} each. "
                                        f"{count} would cost ₹{count*price}.{alternative} "+
                                        defer_cart(count*price,item['id'],count,prior_limits,update=True),'clarify')
                await tool('update_cart_item',dish_id=item['id'],quantity=count)
            else:
                replace=is_edit or bool(re.match(r'^(?:please )?replace (?:my |the )?cart\b',t))
                if is_edit and len(current['items'])>1:
                    return await finish('Which item should I change? Your cart is unchanged.','clarify')
                keep=bool(current['items']) and not replace
                budget=profile['budget'] if is_edit else p.get('budget',prior_limits.get('budget',profile['budget']) if keep else profile['budget'])
                quantity=current['items'][0]['quantity'] if is_edit else p['quantity']
                remaining=budget-current['total'] if keep else budget
                if budget>profile['budget']:return await finish(c.budget_hint(budget,profile['budget']),'clarify')
                allergies=[]
                for a,words in {'peanut':['peanut','groundnut'],'dairy':['dairy','milk'],'gluten':['gluten'],'soy':['soy'],'egg':['egg'],'shellfish':['shellfish'],'tree_nut':['tree nut','nuts']}.items():
                    if any(w in t for w in words) and any(w in t for w in ['no ','without','free','allergic','bina']):allergies.append(a)
                diet='jain' if 'jain' in t else 'veg' if ('vegetarian' in t or re.search(r'\bveg\b',t)) and not re.search(r'non[- ]?veg',t) else None
                limits={'budget':budget,'allergens':list(set(allergies)|set(prior_limits.get('allergens',[]) if keep or is_edit else []))}
                if (keep or is_edit) and prior_limits.get('diet'):limits['diet']=prior_limits['diet']
                if (keep or is_edit) and prior_limits.get('max_eta'):limits['max_eta']=prior_limits['max_eta']
                if diet:limits['diet']=diet
                if p.get('eta'):limits['max_eta']=p['eta']
                if quantity>=10:
                    return await finish('This large order may exceed ₹2,000 and your saved budget. What total budget do you approve?','clarify_high')
                q=p.get('query'); restaurant_note=''
                requested=re.search(r'from (.+?)(?:,|$)',text,re.I)
                restaurant_id=None
                if requested:
                    name=requested.group(1).strip().rstrip('.!?')
                    matches=[r for r in c.R.values() if name.lower() in r['name'].lower() and r['city']==profile['city'] and r['is_open']]
                    if matches:restaurant_id=matches[0]['id']
                    else:restaurant_note=f'I could not find {name} open in your city. Here is a safe alternative: '
                if 'usual' in t:
                    from collections import Counter
                    past=[i for o in reversed(recent) if o['status']!='CANCELLED' for i in o['items']
                          if not restaurant_id or i['restaurant_id']==restaurant_id]
                    if not past or (requested and not restaurant_id):
                        return await finish('I have no matching previous order. What dish would you like?','clarify')
                    frequency=Counter(i['id'] for i in past)
                    usual=max(past,key=lambda i:frequency[i['id']])
                    q=usual['name']
                    restaurant_id=usual['restaurant_id']
                    p.pop('cuisine',None)
                if not q and (p.get('cuisine') or '').lower() in ('dessert','desserts'):
                    q='dessert'
                    p.pop('cuisine')
                meal = re.search(r'\b(?:breakfast|lunch|dinner|meal|snack|food)\b', t)
                broad = (meal and (diet or allergies or p.get('budget') or p.get('eta') or
                                   re.search(r'\b(?:light|healthy|non[- ]?veg)\b',t)))
                recommendation = requested and re.search(r'\b(?:recommend|recommendation|suggest)\b',t)
                if not (q or p.get('cuisine') or p.get('spice') or restaurant_id or is_edit or broad or recommendation):
                    return await finish('I couldn’t identify the food. Which dish or cuisine would you like?','clarify')
                if 'prawn' in t and 'shellfish' in profile['allergens'] or 'egg fried rice' in t and 'egg' in profile['allergens']:
                    return await finish('That dish conflicts with your recorded allergy. Would you like a compatible alternative?','refused')
                if quantity<1:
                    return await finish('Please specify at least one portion. Your cart is unchanged.','clarify')
                args={'max_price':max(0,remaining//quantity),'limit':100}
                if limits.get('allergens'):args['exclude_allergens']=limits['allergens']
                if limits.get('diet'):args['diet']=limits['diet']
                if is_edit and 'less spicy' in t:q=None
                if q:args['query']=q
                if restaurant_id:args['restaurant_id']=restaurant_id
                if p.get('cuisine'):args['cuisine']=p['cuisine']
                if limits.get('max_eta'):args['max_eta_minutes']=limits['max_eta']
                if p.get('spice') and 'less spicy' not in t:args['spice_level']=p['spice']
                # A milder alternative can come from another open restaurant.
                dishes=[]
                if args['max_price']:
                    await tool('search_restaurants',max_price=args['max_price'],max_eta_minutes=args.get('max_eta_minutes'),cuisine=args.get('cuisine'),query=q)
                    dishes=await tool('get_menu',**args)
                if q:
                    dishes=[d for d in dishes if food.matches(d['name'],q)]
                if not dishes:
                    options=await tool('get_menu',**{k:v for k,v in args.items() if k!='max_price'})
                    matches=[d for d in options if not q or food.matches(d['name'],q)]
                    if matches:
                        dish=min(matches,key=lambda d:d['price'])
                        total=(current['total'] if keep else 0)+quantity*dish['price']
                        return await finish(f"{quantity} × {dish['name']} would bring your total to ₹{total}. "
                                            +defer_cart(total,dish['id'],quantity,limits,replace=replace),'clarify')
                if not dishes and (q or args.get('cuisine')):
                    timing = f" within {limits['max_eta']} minutes" if limits.get('max_eta') else ''
                    excluded=sorted(set(profile['allergens'])|set(limits['allergens']))
                    filters={'jain':'Jain','veg':'vegetarian','eggetarian':'eggetarian','nonveg':'non-vegetarian'}[profile['diet']]
                    if excluded:
                        filters+=' · excluding '+', '.join(a.replace('_',' ') for a in excluded)
                    return await finish(f"No matching {q or args['cuisine']} options in {profile['city']} at ₹{args['max_price']} or less per portion{timing}. "
                                        f"Profile: {filters}. Your cart is unchanged. Would you like to try another dish?",'refused')
                if is_edit and 'less spicy' in t:dishes=[d for d in dishes if d['spice_level']<current['items'][0]['spice_level'] and d['id']!=current['items'][0]['id']]
                if not dishes:return await finish('I couldn’t find a dish matching all your constraints. Would you like to change cuisine or budget?','refused')
                if not q and re.search(r'\b(?:light|healthy)\b',t):
                    dishes.sort(key=lambda d:not re.search(r'salad|sprouts|idli|bowl|khichdi',d['name'],re.I))
                d=min(dishes,key=lambda dish:dish['price']) if keep and addition else dishes[0]
                with c.state(token) as s:s['limits']=limits
                try:
                    await tool('add_to_cart',dish_id=d['id'],quantity=quantity,replace=replace)
                except c.RuleError:
                    with c.state(token) as s:s['limits']=prior_limits
                    raise
            pv=await tool('preview_order')
            with c.state(token) as s:s['chat']={'pending':'high' if pv['requires_high_value_confirmation'] else pv['confirmation_id']}
            summary=', '.join(f"{x['quantity']} × {x['name']} from {x['restaurant_name']}" for x in pv['items'])
            if len(pv['items'])>1:
                summary=f"{sum(x['quantity'] for x in pv['items'])} items: {summary}"
            return await finish((restaurant_note if not is_edit else '')+f"{summary}. Total ₹{pv['total']}, ETA {pv['eta_minutes']} minutes. "+('This exceeds ₹2,000. Do you approve the extra spend?' if pv['requires_high_value_confirmation'] else 'Shall I place the order? Reply yes to confirm.'),'preview',cart=pv)
        except c.RuleError as e:return await finish(str(e),'refused')
