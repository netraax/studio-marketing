"""Browser acceptance of the built React dashboard with strictly synthetic APIs."""
from pathlib import Path
from urllib.parse import urlsplit
import json
import mimetypes
from playwright.sync_api import sync_playwright, expect

DIST=Path("dashboard/frontend/dist").resolve()
state={"preferences":{"model":None,"thought_level":None},"models":[],"catalogs":{},"cli_found":True}
models=[{"value":"swe-2-high","name":"SWE-2"},{"value":"swe-2-1-medium","name":"SWE-2.1"}]
actions=[]
def route_handler(route):
    req=route.request
    url=urlsplit(req.url)
    path=url.path
    def reply(body,status=200):
        route.fulfill(status=status,content_type="application/json",body=json.dumps(body))
    if url.hostname!="127.0.0.1":
        return route.abort()
    if path=="/api/projects":
        return reply({"projects":[{"project_id":"vintalyze","name":"Vintalyze"},{"project_id":"pianity","name":"Pianity"}]})
    if path.endswith("/settings") and path.startswith("/api/projects/"):
        brand=path.split("/")[3]
        return reply({"config":{"name":brand.title(),"site_url":"https://example.invalid","gsc_property":"","source":{},"business":{}}})
    if path=="/api/devin/settings":
        if req.method=="PUT":
            state["preferences"]=req.post_data_json
            actions.append(("save",state["preferences"]))
        return reply(state)
    if path=="/api/devin/settings/discover":
        model=req.post_data_json["model"]
        actions.append(("discover",model))
        state["models"]=models
        levels=["minimal","low","medium","high","max"] if model=="swe-2-1-medium" else ["medium","high","max"]
        state["catalogs"][model or ""]={"at":"2026-12-05T00:00:00Z","options":{"thought_level":{"choices":[{"value":v,"name":v.title()} for v in levels]}}}
        return reply(state)
    if path=="/api/devin/capabilities":
        return reply({**state,"models":[m["value"] for m in state["models"]]})
    if path=="/api/devin/mission-types":
        return reply({"types":[{"id":"cycle_complet","label":"Cycle SEO","default_mode":"plan"}],"modes":["plan"],"mode_warning":""})
    if path=="/api/devin/missions":
        if req.method=="POST":
            actions.append(("launch",req.post_data_json))
            return reply({"run_id":"fixture","status":"completed"})
        return reply({"active":[],"history":[]})
    if path=="/api/devin/missions/fixture":
        return reply({"run_id":"fixture","label":"Mission fictive","status":"completed","mode":"plan","events":[],"event_count":0,"requested_config":{"model":"swe-2-high","thought_level":"medium"},"confirmed_config":{"model":"swe-2-high","thought_level":"medium"}})
    if path.endswith("/timeseries"):
        return reply({"series":[]})
    if path.endswith("/workplan/state"):
        return reply({})
    if path.startswith("/api/"):
        return reply({"detail":"Fixture only"},404)
    asset=(DIST/("index.html" if path=="/" else path.lstrip("/"))).resolve()
    if asset.is_relative_to(DIST) and asset.is_file():
        route.fulfill(path=asset,content_type=mimetypes.guess_type(str(asset))[0] or "application/octet-stream")
    else:
        route.fulfill(status=404,body="Fixture only")

with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={"width":1440,"height":960})
    page.route("**/*",route_handler)
    page.goto("http://127.0.0.1:8765/")
    page.get_by_role("button",name="Paramètres",exact=True).click()
    page.get_by_role("heading",name="Configuration IA globale — Devin").wait_for()
    page.get_by_role("button",name="Actualiser les options Devin").click()
    page.get_by_label("Modèle Devin").select_option("swe-2-1-medium")
    page.wait_for_function("document.querySelectorAll('select').length > 1")
    page.get_by_label("Réflexion ACP").select_option("low")
    assert page.get_by_label("Réflexion ACP").locator("option").count()==6
    page.get_by_role("button",name="Enregistrer les préférences IA").click()
    page.get_by_text("Préférences globales enregistrées pour les prochaines missions.",exact=True).wait_for()
    assert state["preferences"]=={"model":"swe-2-1-medium","thought_level":"low"}
    page.locator(".project-picker select").select_option("pianity")
    page.get_by_role("heading",name="Paramètres du projet — Pianity").wait_for()
    page.wait_for_function("Array.from(document.querySelectorAll('select')).some(x=>x.value==='swe-2-1-medium')")
    assert page.get_by_label("Réflexion ACP").input_value()=="low"
    page.screenshot(path="global-devin-settings-fixture.png",full_page=True)
    page.get_by_role("button",name="Devin",exact=True).click()
    page.get_by_role("button",name="Lancer et suivre en direct").click()
    page.get_by_role("button",name="Réglages avancés (modèle, permissions, réflexion)").click()
    expect(page.get_by_label("Modèle Devin")).to_be_enabled()
    expect(page.get_by_label("Modèle Devin").locator("option").first).to_have_text("Hériter du Studio (swe-2-1-medium)")
    page.get_by_label("Modèle Devin").select_option("swe-2-high")
    page.get_by_label("Réflexion ACP").select_option("medium")
    page.get_by_role("button",name="Lancer la mission réelle").click()
    page.get_by_text("Confirmé par ACP avant le prompt : swe-2-high · medium",exact=True).wait_for()
    assert actions[-1][0]=="launch" and actions[-1][1]["model"]=="swe-2-high" and actions[-1][1]["thought_level"]=="medium"
    assert state["preferences"]=={"model":"swe-2-1-medium","thought_level":"low"}
    browser.close()
print("Global preferences, five dynamic levels, cross-project persistence and one-off override: OK (fixtures only)")
