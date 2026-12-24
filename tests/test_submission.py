import time
import pytest
from backend import commerce as c, extras, conversations
from backend.agent import parse


@pytest.fixture
def owner(tmp_path,monkeypatch):
    monkeypatch.setattr(c,'PG',False)
    monkeypatch.setattr(c,'DB','sqlite:///'+str(tmp_path/'guest.db'))
    c.init()
    return c.new_user(c.Profile(address='Hidden address',city='Bengaluru',budget=500))


def test_group_limits_and_revocation(owner):
    key='x'*43
    with c.state(owner,issue=key) as s:
        choices=c.menu(s,max_price=240)
        dish=choices[0]['id']
        c.add(s,dish)
        confirmation=c.preview(s)['confirmation_id']
    result=extras.group_cart(extras.GuestRequest(link=key,dish_id=dish))
    assert 'Hidden address' not in str(result)
    assert result['items'][0]['quantity']==2
    with c.state(owner) as s:
        with pytest.raises(c.RuleError):c.place(s,confirmation)
    with pytest.raises(c.RuleError):
        extras.group_cart(extras.GuestRequest(link=key,dish_id=dish,quantity=10))
    with pytest.raises(c.RuleError):
        extras.group_cart(extras.GuestRequest(link=key,dish_id='D0473'))
    with c.state(owner) as s:
        assert s['cart']=={dish:2}
        s['invite']['expires']=time.time()-1
    with pytest.raises(c.RuleError):extras.group_cart(extras.GuestRequest(link=key))


def test_resume_chat_requires_fresh_approval(owner):
    with c.state(owner,issue='z'*43) as s:
        conversations.initialize(s)
        original=s['active_id']
        s['history']=[{'text':'Dosa','role':'user','tools':[]}]
        dish=c.menu(s,max_price=250)[0]['id']
        c.add(s,dish)
        old=c.preview(s)['confirmation_id']
        conversations.switch(s,None)
        assert not s['cart'] and not s['history'] and 'invite' not in s
        with pytest.raises(c.RuleError):conversations.switch(s,'not-mine')
        conversations.switch(s,original)
        assert s['cart']=={dish:1} and s['history'][0]['text']=='Dosa'
        with pytest.raises(c.RuleError):c.place(s,old)
        assert c.place(s,c.preview(s)['confirmation_id'])['status']=='PLACED'


def test_suggestions_and_hinglish(owner):
    with c.state(owner) as s:
        assert extras.suggestions(s,8)['label']=='Breakfast'
        assert extras.suggestions(s,14)['label']=='Lunch'
        rainy=extras.suggestions(s,14,{'temperature_2m':25,'precipitation':1})
        assert rainy['label']=='Rainy weather' and rainy['items']
        assert all(d['veg_type']=='veg' and d['price']<=500 for d in rainy['items'])
    assert parse('mujhe kuch teekha 300 rupaye ke andar 30 mins mein chahiye')=={'spice':4,'budget':300,'eta':30}
