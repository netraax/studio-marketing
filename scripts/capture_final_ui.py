from pathlib import Path
from playwright.sync_api import sync_playwright
OUT=Path('storage/screenshots-validation'); OUT.mkdir(exist_ok=True)
EDGE=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path=EDGE)
 page=b.new_page(viewport={'width':1440,'height':1000})
 page.goto('http://127.0.0.1:8765/',wait_until='networkidle')
 page.get_by_role('button',name='Influenceurs').first.click(); page.wait_for_selector('.influencer-stats'); page.wait_for_timeout(900)
 page.screenshot(path=str(OUT/'01-dashboard-influenceurs.png'))
 # bascule multimarque vers Pianity
 page.locator('select').first.select_option('pianity'); page.wait_for_timeout(1200)
 page.screenshot(path=str(OUT/'05-dashboard-pianity.png'))
 vals=page.locator('.influencer-stats').inner_text()
 print(vals.replace('\n',' | '))
 b.close()
