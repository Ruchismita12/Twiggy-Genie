"""Account-local conversations. Orders and preferences remain account-wide."""
from uuid import uuid4
from . import commerce as c


def initialize(s):
    if 'active_id' in s:
        return
    s['active_id'] = uuid4().hex
    s['saved'] = {}
    history = s.setdefault('history', [])
    offset = s.pop('history_start', 0)
    if offset:
        s['saved'][uuid4().hex] = {'history': history[:offset], 'cart': {}, 'limits': {}}
        s['history'] = history[offset:]


def title(messages):
    return next((m['text'].strip()[:72] for m in messages if m['role']=='user'), 'New conversation')


def switch(s, target):
    initialize(s)
    if target == s['active_id']:
        return
    if target and target not in s['saved']:
        raise c.RuleError('Conversation unavailable')
    if s['history'] or s['cart']:
        s['saved'][s['active_id']] = {k:s[k] for k in ('history','cart','limits')}
    restored = s['saved'].pop(target) if target else {'history':[], 'cart':{}, 'limits':{}}
    s.update(restored)
    s['active_id'] = target or uuid4().hex
    s['chat'] = {}
    s.pop('invite',None)
    c.changed(s)
    try:
        c.check_cart(s)
    except c.RuleError:
        s['cart'] = {}
        s['limits'] = {}
        s['history'].append({'role':'genie','tools':[],
            'text':'The saved cart no longer meets your preferences or availability. Please choose your items again.'})


def summary(s):
    initialize(s)
    chats = [{'id':s['active_id'], 'title':title(s['history'])}]
    chats.extend({'id':key, 'title':title(s['saved'][key]['history'])} for key in reversed(s['saved']))
    return {'active_id':s['active_id'], 'conversations':chats, 'cart':c.cart(s),
            'invite_expires':s.get('invite',{}).get('expires')}
