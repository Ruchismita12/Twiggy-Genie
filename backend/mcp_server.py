from contextvars import ContextVar
from typing import Any, Annotated, TypeVar, Generic, Literal
from pydantic import BaseModel, Field
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from . import commerce as c

token_context=ContextVar('token')
mcp=FastMCP('Twiggy Genie',stateless_http=True,json_response=True,transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
class Dish(BaseModel):
    id:str
    restaurant_id:str
    restaurant_name:str
    name:str
    veg_type:Literal['veg','egg','nonveg']
    jain_friendly:bool
    spice_level:int
    allergens:list[str]
    price:int
    prep_minutes:int
    rating:float
    eta_minutes:int
class Restaurant(BaseModel):
    id:str
    name:str
    city:str
    cuisine:str
    lat:float
    lng:float
    rating:float
    open_hours:str
    is_open:bool
    price_band:int
    min_price:int
    eta_minutes:int
    matching_dishes:list[Dish]
class Item(Dish):
    quantity:int
    line_total:int
class Cart(BaseModel):
    items:list[Item]
    total:int
    eta_minutes:int
    version:int
    budget:int
class Preview(Cart):
    confirmation_id:str|None=None
    expires_in_seconds:int|None=None
    requires_high_value_confirmation:bool
    message:str|None=None
class Order(Cart):
    order_id:str
    status:Literal['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED']
    placed_at:float
    address:str
T=TypeVar('T')
class Result(BaseModel,Generic[T]):
    ok:bool
    data:T|None=None
    error:str|None=None
def invoke(token,name,kwargs):
    functions={'search_restaurants':c.search,'get_menu':c.menu,'add_to_cart':c.add,'view_cart':c.cart,'update_cart_item':c.update,'preview_order':c.preview,'place_order':c.place,'track_order':c.track,'cancel_order':c.cancel}
    try:
        with c.state(token) as s:
            return Result(ok=True,data=functions[name](s,**kwargs))
    except (c.RuleError,TypeError,ValueError) as e:return Result(ok=False,error=str(e))
def call(name,kwargs):return invoke(token_context.get(),name,kwargs).model_dump()
@mcp.tool()
def search_restaurants(city:str|None=None,cuisine:str|None=None,query:str|None=None,max_price:int|None=None,max_eta_minutes:int|None=None,min_rating:float|None=None,veg_only:bool=False,limit:Annotated[int,Field(ge=1,le=120)]=20,diet:str|None=None,exclude_allergens:list[str]|None=None)->Result[list[Restaurant]]:
    """Find open restaurants in your city with matching safe dishes; description text is deliberately omitted. Query matches dish name."""
    return call('search_restaurants',locals())
@mcp.tool()
def get_menu(restaurant_id:str|None=None,query:str|None=None,cuisine:str|None=None,max_price:int|None=None,max_eta_minutes:int|None=None,min_rating:float|None=None,veg_only:bool=False,spice_level:int|None=None,exclude_allergens:list[str]|None=None,diet:str|None=None,limit:Annotated[int,Field(ge=1,le=300)]=100)->Result[list[Dish]]:
    """List safe dishes, optionally at one restaurant. Spice level is the minimum, 1–5."""
    return call('get_menu',locals())
@mcp.tool()
def add_to_cart(dish_id:str,quantity:Annotated[int,Field(ge=1,le=100)]=1,replace:bool=False)->Result[Cart]:
    """Add a dish by exact dataset ID. Replace clears previous cart only if explicitly requested. Diet, allergens, budget and city are enforced."""
    return call('add_to_cart',locals())
@mcp.tool()
def view_cart()->Result[Cart]:
    """Read own live cart, totals and ETA."""
    return call('view_cart',{})
@mcp.tool()
def update_cart_item(dish_id:str,quantity:Annotated[int,Field(ge=0,le=100)])->Result[Cart]:
    """Set quantity; zero removes an item. Invalidates earlier preview."""
    return call('update_cart_item',locals())
@mcp.tool()
def preview_order(high_value_acknowledged:bool=False)->Result[Preview]:
    """Preview order and mint a one-time confirmation ID valid for five minutes. If total >2000, get explicit additional approval before setting high_value_acknowledged."""
    return call('preview_order',locals())
@mcp.tool()
def place_order(confirmation_id:str)->Result[Order]:
    """Only call after explicit user approval of the exact preview. One-use, user-bound, expiring ID required."""
    return call('place_order',locals())
@mcp.tool()
def track_order(order_id:str)->Result[Order]:
    """Track one of the authenticated user's orders."""
    return call('track_order',locals())
@mcp.tool()
def cancel_order(order_id:str)->Result[Order]:
    """Cancel own order before preparation starts."""
    return call('cancel_order',locals())
