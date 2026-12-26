from backend.agent import parse
from backend import commerce, food


def test_biriyani_and_minutes():
    request = 'I am craving Chicken Biriyani under 400 . I need it delivered by 60 mins'
    assert parse(request) == {'query': 'chicken biryani', 'budget': 400, 'eta': 60}


def test_eta_is_not_a_rupee_budget():
    assert parse('a vegetarian lunch within 30 minutes') == {'eta':30}


def test_catalog_names_are_preserved():
    for name in {food.dish_name(d['name']) for d in commerce.D.values()}:
        assert parse(f'I want {name} under 500')['query'] == name


def test_dessert_request_filters_by_dish():
    request = 'I want desert under 500 . I need it by 45 mins'
    assert parse(request) == {'query':'dessert', 'budget':500, 'eta':45}
    state = {'profile':commerce.Profile(city='Mumbai',diet='nonveg').model_dump(),
             'limits':{}, 'cart':{}}
    assert not commerce.menu(state, query='dessert', max_price=500, max_eta_minutes=45)
    state['profile']['city']='Bengaluru'
    rows = commerce.menu(state, query='dessert', max_price=500, max_eta_minutes=45)
    assert rows
    assert all(food.dish_name(d['name']) in food.DESSERTS and d['price'] <= 500
               and d['eta_minutes'] <= 45 for d in rows)


def test_specific_requests():
    for phrase, query in [('brownies','brownie'), ('sweet','dessert'),
                          ('chicken biriyani','chicken biryani'), ('gulab jamun','gulab jamun'),
                          ('paneer butter masala','paneer butter masala'),('ice cream','ice cream')]:
        assert parse('Please get me '+phrase)['query'] == query
    assert not food.matches('Mutton Biryani','desert')
    assert not food.matches('Chicken Kathi Roll','Chicken Biryani')
    assert not food.matches('Gulab Jamun','ice cream')


def test_hindi_breakfast_selection():
    from backend.agent import hindi_breakfast
    assert hindi_breakfast('एक इडली डोसा')=='ask'
    assert hindi_breakfast('एक इडली और एक डोसा')=='both'
    assert hindi_breakfast('सिर्फ डोसा')=='add 1 dosa'
    assert hindi_breakfast('सिर्फ इडली')=='add 1 idli'
    assert hindi_breakfast('दो डोसा')=='add 2 dosa'
    assert hindi_breakfast('एक डोसा बिना प्याज') is None
