from datetime import datetime
from unittest.mock import Mock

from app.plugins.ikuairouterbackup import IkuaiRouterBackup, scheduler_sdk


def test_vue_save_refreshes_host_schedule(tmp_path, monkeypatch):
    plugin = IkuaiRouterBackup.__new__(IkuaiRouterBackup)
    plugin.get_data_path = lambda: tmp_path
    plugin.update_config = Mock()
    plugin.init_plugin({"enabled": False, "monitor_enable": False})
    refresh = Mock(side_effect=lambda _: jobs.append(plugin.get_service()))
    jobs = []
    monkeypatch.setattr(scheduler_sdk, "update_plugin_job", refresh)
    config = dict(enabled=True, cron="  30   2 * * * ", monitor_enable=False)
    assert plugin.save_vue_config(config)["success"]
    refresh.assert_called_once_with("IkuaiRouterBackup")
    service, = [job for job in jobs[-1] if job["id"] == "IkuaiRouterBackupService"]
    assert service["func"] == plugin.run_backup_job
    trigger = service["trigger"]
    now = datetime(2026, 1, 1, 0, tzinfo=trigger.timezone)
    assert trigger.get_next_fire_time(None, now).strftime("%H:%M") == "02:30"
    assert not plugin._scheduler
    assert not plugin.save_vue_config(dict(config, cron="61 3 * * *"))["success"]
    assert plugin._cron == "30 2 * * *"
    assert plugin.save_vue_config(dict(config, enabled=False))["success"]
    assert jobs[-1] == []
