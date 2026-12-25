"""Optional browser smoke test; run both services first."""
import os,secrets
from pathlib import Path
out = Path('artifacts')
out.mkdir(exist_ok=True)
from playwright.sync_api import sync_playwright,expect
BASE=os.getenv('WEB_URL','http://127.0.0.1:3000')
with sync_playwright() as p:
    args={'headless':True}
    if os.getenv('CHROMIUM_PATH'):args['executable_path']=os.environ['CHROMIUM_PATH']
    browser=p.chromium.launch(**args)
    recording = {'record_video_dir':str(out),'record_video_size':{'width':1440,'height':900}} if os.getenv('RECORD_DEMO') else {}
    page=browser.new_page(viewport={'width':1440,'height':900}, **recording)
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.on('console',lambda msg: errors.append(msg.text) if msg.type=='error' and 'useEffect' in msg.text else None)
    page.goto(BASE)
    email=secrets.token_hex(8)+'@example.invalid'
    password=secrets.token_urlsafe(16)
    expect(page.get_by_role('button',name='Quick demo')).to_have_count(0)
    page.get_by_label('Email',exact=True).fill(email)
    page.get_by_label('Password',exact=True).fill(password)
    page.get_by_role('button',name='Create account').click()
    expect(page.get_by_text('Account created!',exact=False)).to_be_visible(timeout=35000)
    expect(page.locator('.chat')).to_have_count(0)
    expect(page.get_by_label('Email',exact=True)).to_have_value(email)
    expect(page.get_by_label('Password',exact=True)).to_have_value('')
    page.get_by_label('Password',exact=True).fill(password)
    page.get_by_role('button',name='Sign in to Genie').click()
    expect(page.get_by_text('What are you craving?')).to_be_visible(timeout=45000)
    page.get_by_role('button',name='Something spicy',exact=False).click()
    expect(page.get_by_role('button',name='Confirm order')).to_be_visible(timeout=20000)
    expect(page.get_by_text('preview order',exact=False)).to_be_visible()
    page.screenshot(path=out/'twiggy-chat.png')
    if recording: page.wait_for_timeout(3500)
    page.get_by_role('button',name='Confirm order').click()
    expect(page.get_by_text('Order placed!',exact=False)).to_be_visible(timeout=15000)
    expect(page.get_by_text('PLACED',exact=True)).to_be_visible(timeout=15000)
    page.screenshot(path=out/'twiggy-order.png')
    if recording: page.wait_for_timeout(4000)
    assert not errors, errors
    page.context.close()
    browser.close()
print('Browser smoke: signup and sign-in → chat → preview → confirmation → tracking passed.')
