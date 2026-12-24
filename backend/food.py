"""Match food requests against dish names, independently of restaurant labels."""
import re

DESSERTS = {'chocolate brownie', 'fruit custard', 'gulab jamun', 'rasmalai', 'peanut chikki'}
ALIASES = {
    'biriyani': 'biryani', 'briyani': 'biryani', 'biryanis': 'biryani',
    'desert': 'dessert', 'deserts': 'dessert', 'desserts': 'dessert',
    'sweet': 'dessert', 'sweets': 'dessert', 'meetha': 'dessert',
    'brownies': 'brownie', 'dosas': 'dosa', 'idlis': 'idli',
    'rolls': 'roll', 'salads': 'salad', 'parathas': 'paratha',
    'chili': 'chilli', 'prawns': 'prawn', 'noodle': 'noodles',
}

def normalize(text):
    words = re.findall(r'\w+', text.lower())
    return ' '.join(ALIASES.get(w, w) for w in words)

def dish_name(name):
    return normalize(name.split(' (')[0])

def matches(name, query):
    food = dish_name(name)
    phrase = normalize(query)
    if phrase == 'dessert':
        return food in DESSERTS
    return bool(phrase) and f' {phrase} ' in f' {normalize(name)} '

def terms(dishes):
    names = {dish_name(d['name']) for d in dishes}
    phrases = {'pizza', 'burger', 'ice cream', 'pasta', 'sushi', 'cake', 'sandwich'}
    for name in names:
        words = name.split()
        for i in range(len(words)):
            for j in range(i+1, len(words)+1):
                phrase = ' '.join(words[i:j])
                if phrase not in {'veg','butter','masala','fried','grilled','dum','pao','kung','fry','pav','chilli','hyderabadi'}:
                    phrases.add(phrase)
    return sorted(phrases, key=lambda s: (-len(s.split()), -len(s), s))
