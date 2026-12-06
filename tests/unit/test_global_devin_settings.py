"""Synthetic tests: no Devin process, Google API, SMTP or production data."""
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
from dashboard.backend import devin_settings as ai
from dashboard.backend import devin_bridge as marketing
from dashboard.backend import influencer_devin as crm
from dashboard.backend.acp import AcpError

def opt(category,current,values,id=None):
    return {"category":category,"id":id or category,"type":"select","currentValue":current,
            "options":[{"name":"Group","options":[{"value":v,"name":v} for v in values]}]}
def options(model="swe-2-high",thought="high",levels=("medium","high","max")):
    return [opt("model",model,["swe-2-high","swe-2-1-medium","swe-2-1-max"],"model-real"),
            opt("thought_level",thought,levels,"effort-real")]

def test_defaults_and_overrides(tmp_path):
    path=tmp_path/"db.sqlite"
    with sqlite3.connect(path) as c:
        assert ai.resolve(c)==ai.DEFAULTS
        ai._write(c,"preferences",{"model":"swe-2-1-medium","thought_level":"max"})
    with sqlite3.connect(path) as c:
        assert ai.resolve(c)=={"model":"swe-2-1-medium","thought_level":"max"}
        assert ai.resolve(c,"swe-2-high")=={"model":"swe-2-high","thought_level":None}
        assert ai.resolve(c,None,"high")=={"model":"swe-2-1-medium","thought_level":"high"}
        assert ai.resolve(c,ai.CLI_DEFAULT)==ai.DEFAULTS
        assert ai.resolve(c,None,ai.CLI_DEFAULT)=={"model":"swe-2-1-medium","thought_level":None}

def test_live_options_and_verification():
    client=Mock()
    expanded=["minimal","low","medium","high","max"]
    client.set_config_option.side_effect=[
        {"configOptions":options("swe-2-1-medium","medium",expanded)},
        {"configOptions":options("swe-2-1-medium","low",expanded)}]
    out=ai.apply(client,"s",options(),{"model":"swe-2-1-medium","thought_level":"low"})
    assert ai.confirmed(out)=={"model":"swe-2-1-medium","thought_level":"low"}
    assert [c.args for c in client.set_config_option.call_args_list]==[("s","model-real","swe-2-1-medium"),("s","effort-real","low")]
    client.set_config_option.side_effect=None
    client.set_config_option.return_value={"configOptions":options()}
    with pytest.raises(AcpError):
        ai.apply(client,"s",options(),{"model":"swe-2-1-medium","thought_level":None})

def test_discovery_and_save(tmp_path):
    path=tmp_path/"db.sqlite"
    path.touch()
    client=Mock()
    client.initialize.return_value={"protocolVersion":1}
    client.new_session.return_value={"sessionId":"fixture","configOptions":options()}
    client.set_config_option.return_value={"configOptions":options("swe-2-1-medium","medium",["minimal","low","medium","high","max"])}
    client.alive=False
    data=ai.discover(path,tmp_path,"swe-2-1-medium",factory=lambda **_:client)
    assert len(data["catalogs"]["swe-2-1-medium"]["options"]["thought_level"]["choices"])==5
    assert data["preferences"]==ai.DEFAULTS
    client.prompt_async.assert_not_called()
    client.close.assert_called_once()
    with sqlite3.connect(path) as c:
        ai.save(c,{"model":"swe-2-1-medium","thought_level":"low"})
        with pytest.raises(ValueError):
            ai.save(c,{"model":"swe-2-high","thought_level":"low"})
    with sqlite3.connect(path) as c:
        assert ai.preferences(c)["thought_level"]=="low"

def test_discovery_failure_does_not_change_preferences(tmp_path):
    path=tmp_path/"db.sqlite";path.touch()
    client=Mock()
    client.initialize.return_value={"protocolVersion":1}
    client.new_session.return_value={"sessionId":"fixture","configOptions":options()}
    client.set_config_option.return_value={"configOptions":options()}
    client.alive=False
    with pytest.raises(AcpError):
        ai.discover(path,tmp_path,"swe-2-1-medium",factory=lambda **_:client)
    client.close.assert_called_once()
    client.prompt_async.assert_not_called()
    with sqlite3.connect(path) as c:
        assert ai.state(c)["catalogs"]=={}

def test_both_managers_snapshot_preferences(tmp_path):
    path=tmp_path/"db.sqlite"
    with sqlite3.connect(path) as c:
        ai._write(c,"preferences",{"model":"swe-2-1-medium","thought_level":"max"})
    ctx=SimpleNamespace(raw_config={},hosts=[],language="fr",languages=["fr"],capabilities={})
    m=marketing.MissionManager()
    i=crm.InfluencerDevinManager()
    with patch.object(marketing,"DB_PATH",path),patch.object(crm,"DB_PATH",path),patch("engine.project_context.resolve_project",return_value=ctx),patch.object(m,"_persist"),patch.object(i,"_persist"),patch.object(i,"build_prompt",return_value="fixture"),patch("threading.Thread"):
        a=m.start("pianity","audit_technique",None,None,None,None)
        b=i.start("vintalyze","influencer_analysis",{},influencer_id=1,force=True)
        with sqlite3.connect(path) as c:
            ai._write(c,"preferences",{"model":"swe-2-high","thought_level":"high"})
        assert a.requested_config==b.requested_config=={"model":"swe-2-1-medium","thought_level":"max"}
        c=m.start("vintalyze","opportunites",None,None,None,None)
        assert c.requested_config=={"model":"swe-2-high","thought_level":"high"}

@pytest.mark.parametrize("kind",["marketing","crm"])
def test_refused_model_never_prompts(tmp_path,kind):
    client=Mock()
    client.new_session.return_value={"sessionId":"fixture","configOptions":options()}
    client.set_config_option.return_value={"configOptions":options()}
    if kind=="marketing":
        manager=marketing.MissionManager()
        run=marketing.DevinMissionRun("r","pianity","audit_technique","fixture","plan","swe-2-1-medium","max")
        module=marketing
    else:
        manager=crm.InfluencerDevinManager()
        run=crm.InfluencerDevinRun("r","pianity","influencer_analysis",1,None,"",{},"fixture","swe-2-1-medium","max")
        module=crm
    with patch.object(module,"AcpConnection",return_value=client),patch.object(manager,"_persist"):
        if kind=="crm":
            with patch.object(crm,"WORKSPACES",tmp_path):
                manager._execute(run)
        else:
            manager._execute(run)
    assert run.status=="failed"
    assert run.confirmed_config is None
    client.prompt_async.assert_not_called()
    client.close.assert_called_once()

def test_history_is_not_rewritten(tmp_path):
    with sqlite3.connect(tmp_path/"db.sqlite") as c:
        ai.record(c,"marketing","r",{"model":"one","thought_level":None})
        ai.record(c,"marketing","r",{"model":"one","thought_level":None},{"model":"one","thought_level":"high"})
        assert ai.evidence(c,"marketing","r")["confirmed_config"]["model"]=="one"
        assert ai.evidence(c,"influencer","r")=={}
