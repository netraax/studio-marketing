from pathlib import Path
from playwright.sync_api import sync_playwright
OUT=Path('storage/screenshots-validation'); OUT.mkdir(parents=True,exist_ok=True)
EDGE=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,executable_path=EDGE)
    page=browser.new_page(viewport={'width':1440,'height':1000},device_scale_factor=1)
    page.goto('http://127.0.0.1:8765/',wait_until='networkidle')
    page.get_by_role('button',name='Influenceurs').first.click()
    page.wait_for_selector('.influencer-stats',timeout=10000)
    page.wait_for_timeout(1200)
    page.screenshot(path=str(OUT/'01-dashboard-influenceurs.png'))
    page.locator('.table-wrap').scroll_into_view_if_needed(); page.wait_for_timeout(400)
    page.screenshot(path=str(OUT/'02-table-influenceurs.png'))
    row=page.locator('.influencer-table tbody tr').first
    row.locator('td').nth(2).click()
    page.wait_for_selector('.influencer-drawer',timeout=8000); page.wait_for_timeout(800)
    page.screenshot(path=str(OUT/'03-fiche-influenceur.png'))
    page.locator('.drawer-close').click()
    page.get_by_role('button',name='Messagerie').click()
    page.wait_for_selector('.mail-layout',timeout=8000); page.wait_for_timeout(700)
    page.screenshot(path=str(OUT/'04-messagerie.png'))
    browser.close()
print('captures écrites dans',OUT)
