import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from velindeploy.config import load_config
from velindeploy.pipeline import Pipeline
from velindeploy.state import DeployState, ReleaseRecord, StateStore


@pytest.fixture
def project_dir(tmp_path: Path) -> Path:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "deploy-production.sh").write_text("#!/bin/bash\nexit 0\n")
    (tmp_path / "scripts" / "deploy-production.sh").chmod(0o755)
    (tmp_path / ".velin-deploy.yml").write_text(
        f"""
name: test-app
path: {tmp_path}
git:
  remote: origin
  branch: main
backup:
  enabled: true
  dir: {tmp_path / "backups"}
  keep: 3
deploy:
  script: scripts/deploy-production.sh
health:
  url: http://127.0.0.1/up
  retries: 1
"""
    )
    return tmp_path


def test_load_config(project_dir: Path) -> None:
    cfg = load_config(project_dir)
    assert cfg.name == "test-app"
    assert cfg.health.url == "http://127.0.0.1/up"


def test_state_roundtrip(tmp_path: Path) -> None:
    store = StateStore(tmp_path / "state.json")
    state = DeployState(
        current_release="abc",
        history=[ReleaseRecord(id="abc", sha="sha", status="success", started_at="t")],
    )
    store.save(state)
    loaded = store.load()
    assert loaded.current_release == "abc"
    assert loaded.history[0].status == "success"


@patch("velindeploy.pipeline.health_check")
@patch("velindeploy.pipeline.create_backup")
@patch("velindeploy.pipeline.git_pull")
@patch("velindeploy.pipeline.git_current_sha", return_value="oldsha1234567890")
def test_pipeline_run_success(
    mock_sha,
    mock_pull,
    mock_backup,
    mock_health,
    project_dir: Path,
) -> None:
    mock_pull.return_value = ("oldsha1234567890", "newsha1234567890")
    mock_backup.return_value = project_dir / "backups" / "snap.tar.gz"
    (project_dir / "backups").mkdir(exist_ok=True)
    (project_dir / "backups" / "snap.tar.gz").write_text("x")

    pipe = Pipeline(load_config(project_dir))
    record = pipe.run()
    assert record.status == "success"
    assert record.sha.startswith("newsha")

    state = StateStore(pipe.cfg.state_file).load()
    assert state.current_release == record.id


@patch("velindeploy.pipeline.send_notification")
@patch("velindeploy.pipeline.health_check", side_effect=Exception("health fail"))
@patch("velindeploy.pipeline.restore_backup")
@patch("velindeploy.pipeline.git_reset_hard")
@patch("velindeploy.pipeline.create_backup")
@patch("velindeploy.pipeline.git_pull")
@patch("velindeploy.pipeline.git_current_sha", return_value="oldsha1234567890")
def test_pipeline_run_failure_triggers_rollback(
    mock_sha,
    mock_pull,
    mock_backup,
    mock_reset,
    mock_restore,
    mock_health,
    mock_notify,
    project_dir: Path,
) -> None:
    mock_pull.return_value = ("oldsha1234567890", "newsha1234567890")
    archive = project_dir / "backups" / "snap.tar.gz"
    archive.parent.mkdir(exist_ok=True)
    archive.write_text("x")
    mock_backup.return_value = archive

    pipe = Pipeline(load_config(project_dir))
    with pytest.raises(Exception):
        pipe.run()

    mock_restore.assert_called_once()
    mock_reset.assert_called_once()
