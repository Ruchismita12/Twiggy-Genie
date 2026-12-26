from backend.agent import quantity_edit, preview_line, named_addition, requested_quantity


def test_named_addition_preserves_quantity():
    for message in ('also add 3 medu vada to it', 'Please also add three medu vadas to my cart.'):
        assert named_addition(message)=={'quantity':3,'query':'medu vada'}
    assert named_addition('also add 3 medu vada without peanuts') is None


def test_duplicate_suggestion_preserves_selected_price():
    from backend.commerce import Profile
    state={'profile':Profile(city='Mumbai',diet='jain',allergens=['peanut','tree_nut']).model_dump(),'limits':{}}
    text='Add 1 × Millet Khichdi (Combo) from Dragon Point 62 to my cart'
    assert preview_line(text,state=state)[1]['price']==270
    assert preview_line(text,'D1535',state)[1]['price']==405
    assert preview_line(text,'D1541',state)[1]['id']=='D1541'
    assert preview_line(text,'D0473',state)[1] is None


def test_add_copied_dish_with_cart_suffix():
    for text in ('add 3 × Kung Pao Chicken (Special) from Royal Co 19 to it',
                 'Please add 3 x Kung Pao Chicken (Special) from Royal Co 19 to my cart.',
                 '3 × Kung Pao Chicken (Special) from Royal Co 19.'):
        count,dish=preview_line(text)
        assert count==3 and dish['id']=='D0473'


def test_relative_and_absolute_quantities():
    assert quantity_edit('add 3 items for this') == (True, 3)
    assert quantity_edit('Add three more') == (True, 3)
    assert quantity_edit('add 1 more chilli paneer to it') == (True, 1)
    assert quantity_edit('add one more chilli paneer to it') == (True, 1)
    assert requested_quantity('add 1 more',1)==2
    assert requested_quantity('add 2 more chilli paneer',2)==4
    assert requested_quantity('make it 4',2)==4
    assert quantity_edit('make it 3') == (False, 3)
    assert quantity_edit('3') is None
    assert quantity_edit('add 3 total') == (False, 3)
    assert quantity_edit('add 3 chicken biryanis') is None


def test_combined_cart_budget_and_preview():
    import pytest
    from backend import commerce as c
    state={'profile':c.Profile(city='Bengaluru',diet='nonveg',budget=2000).model_dump(),
           'cart':{},'version':0,'limits':{},'orders':{}}
    c.add(state,'D0473',3)
    old=c.preview(state)
    c.add(state,'D2118',1)
    with pytest.raises(c.RuleError):
        c.place(state,old['confirmation_id'])
    with pytest.raises(c.RuleError,match='budget'):
        c.add(state,'D2118',4)
    assert state['cart']=={'D0473':3,'D2118':1}
    state['limits']['budget']=1130
    preview=c.preview(state)
    assert preview['total']==1130
    assert sum(item['quantity'] for item in preview['items'])==4
    assert len({item['restaurant_id'] for item in preview['items']})==2
    assert preview['eta_minutes']==max(item['eta_minutes'] for item in preview['items'])
