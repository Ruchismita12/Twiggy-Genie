from backend.agent import quantity_edit, preview_line


def test_add_copied_dish_with_cart_suffix():
    for text in ('add 3 × Kung Pao Chicken (Special) from Royal Co 19 to it',
                 'Please add 3 x Kung Pao Chicken (Special) from Royal Co 19 to my cart.',
                 '3 × Kung Pao Chicken (Special) from Royal Co 19.'):
        count,dish=preview_line(text)
        assert count==3 and dish['id']=='D0473'


def test_relative_and_absolute_quantities():
    assert quantity_edit('add 3 items for this') == (True, 3)
    assert quantity_edit('Add three more') == (True, 3)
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
