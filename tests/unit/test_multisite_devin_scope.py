"""Cross-project API checks without launching Devin."""
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from dashboard.backend import app as api

@pytest.mark.parametrize("operation", ["detail", "cancel", "permission"])
def test_foreign_run_rejected(monkeypatch, operation):
    monkeypatch.setattr(api.manager, "get", lambda rid: SimpleNamespace(project_id="other"))
    def forbidden(*args, **kwargs):
        pytest.fail("foreign run mutation")
    monkeypatch.setattr(api.manager, "cancel", forbidden)
    monkeypatch.setattr(api.manager, "answer_permission", forbidden)
    with pytest.raises(HTTPException) as exc:
        if operation == "detail":
            api.get_devin_mission("run", "third")
        elif operation == "cancel":
            api.cancel_mission("run", "third")
        else:
            api.answer_permission("run", api.PermissionAnswer(option_id="ok"), "third")
    assert exc.value.status_code == 404
