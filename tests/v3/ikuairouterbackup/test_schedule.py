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


def test_standard_save_changes_backup_time_and_preview(tmp_path):
    """模拟宿主保存后重新初始化、按相同服务 ID 替换任务。"""
    from apscheduler.schedulers.background import BackgroundScheduler

    plugin = IkuaiRouterBackup.__new__(IkuaiRouterBackup)
    plugin.get_data_path = lambda: tmp_path
    plugin.update_config = Mock()
    scheduler = BackgroundScheduler()
    scheduler.start(paused=True)
    try:
        for cron, expected in (("0 1 * * *", "01:00"), ("35  17 * * *", "17:35")):
            plugin.init_plugin(dict(enabled=True, monitor_enable=False, cron=cron))
            saved = plugin.update_config.call_args.args[0]["cron"]
            preview = plugin._api_handler.preview_schedule(saved)
            assert preview["ok"] and preview["next_run"].endswith(expected)
            for service in plugin.get_service():
                scheduler.add_job(service["func"], service["trigger"], id=service["id"], replace_existing=True)
            job = scheduler.get_job("IkuaiRouterBackupService")
            assert job.next_run_time.strftime("%H:%M") == expected
            assert str(job.trigger.timezone) == preview["timezone"]
        assert len(scheduler.get_jobs()) == 2  # 备份和监控
        assert not plugin._api_handler.preview_schedule("60 17 * * *")["ok"]
        assert plugin._cron == "35 17 * * *"
        plugin.init_plugin(dict(enabled=True, monitor_enable=False, cron=None))
        assert not any(s["id"] == "IkuaiRouterBackupService" for s in plugin.get_service())
    finally:
        scheduler.shutdown()
