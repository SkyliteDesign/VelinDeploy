from pathlib import Path

from velindeploy.enterprise import export_audit_log


def test_audit_export(tmp_path: Path) -> None:
    state = tmp_path / "state.json"
    state.write_text(
        '{"history":[{"id":"r1","sha":"abc","status":"success","started_at":"t","finished_at":"t","message":null}]}'
    )
    out = tmp_path / "audit.csv"
    export_audit_log(state, out)
    content = out.read_text()
    assert "r1" in content
    assert "success" in content
