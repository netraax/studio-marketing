"""Production checks must not fall back to another project's site."""
from engine import production_check as pc

def test_correct_site_and_foreign_rec(monkeypatch):
    monkeypatch.setattr(pc, "project_site", lambda p: "https://third.example")
    seen = []
    def fetch(url):
        seen.append(url)
        return 200, "<urlset/>"
    monkeypatch.setattr(pc, "_fetch", fetch)
    rec = {"project_id": "third", "title": "sitemap"}
    assert pc.verify_recommendation(rec, project_id="third")["verified"]
    assert pc.verify_recommendation(rec, project_id="other")["verified"] is None
    assert seen == ["https://third.example/sitemap.xml"]

def test_unknown_page_requires_manual(monkeypatch):
    monkeypatch.setattr(pc, "project_site", lambda p: "https://third.example")
    assert pc.verify_recommendation({"project_id": "third", "title": "canonical"}, project_id="third")["verified"] is None
    assert pc._target_path({"page_url": "https://other.example/x"}, "https://third.example") is None
