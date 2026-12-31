from types import SimpleNamespace
from unittest.mock import Mock

from app.plugins.openwrtbackup import OpenWrtBackup
from app.plugins.openwrtbackup.backup import storage


def test_multiple_targets(tmp_path, monkeypatch):
    helper = Mock()
    helper.get_storagies.return_value = [
        SimpleNamespace(id=ref, type="drive", name=ref) for ref in ("one", "two")
    ]
    helper.get_storage.side_effect = lambda ref: SimpleNamespace(id=ref)
    monkeypatch.setattr(storage, "StorageHelper", lambda: helper)
    chain = Mock()
    monkeypatch.setattr(storage, "StorageChain", lambda: chain)
    chain.get_folder.side_effect = lambda storage, path: SimpleNamespace(storage=storage)
    name = "backup_20261224_010203.tar.gz"
    chain.upload_file.side_effect = [None, SimpleNamespace(storage="two", name=name)]
    def item(filename):
        return SimpleNamespace(name=filename, storage="two", type="file")
    old = item("backup_20260101_000000.tar.gz")
    chain.list_files.return_value = [item(name), old, item("other.tar.gz")]
    plugin = OpenWrtBackup.__new__(OpenWrtBackup)
    plugin.update_config = Mock()
    plugin.get_data_path = lambda: tmp_path / "local"
    config = dict(enabled=True, enable_webdav=True)
    for ref in ("one", "two"):
        key = storage.field_prefix(ref)
        config.update({key+"enabled": True, key+"path": "/"+ref, key+"keep": 1})
    plugin.init_plugin(config)
    assert plugin.get_service()[0]["func"] == plugin.run_backup_job
    form, defaults = plugin.get_form()
    assert "VSelect" in str(form) and "添加备份目标" in str(form)
    assert "启用本地备份" not in str(form)
    keys = ["local", storage.field_prefix("one"), storage.field_prefix("two")]
    assert defaults["storage_selection"] == keys
    assert [item["value"] for item in defaults["storage_choices"]] == keys
    assert plugin.update_config.call_args.args[0]["storage_selection"] == keys
    src = tmp_path / name
    src.write_bytes(b"backup")
    executor = plugin._backup_executor
    executor.openwrt_client = Mock()
    executor.openwrt_client.connect.return_value = (Mock(), None)
    executor.openwrt_client.create_backup.return_value = (True, None, name, str(src))
    executor._upload_to_webdav = Mock(return_value=(True, None))
    executor._cleanup_webdav_backups = Mock()
    success, error, _ = executor._perform_backup_once()
    assert not success and "one" in error
    assert (tmp_path / "local" / name).read_bytes() == b"backup"
    assert not src.exists()
    assert chain.upload_file.call_count == 2
    chain.delete_file.assert_called_once_with(old)
    executor._upload_to_webdav.assert_called_once()


def test_no_target_does_not_download(tmp_path):
    plugin = OpenWrtBackup.__new__(OpenWrtBackup)
    plugin.update_config = Mock()
    plugin.get_data_path = lambda: tmp_path
    plugin.init_plugin(dict(enable_local_backup=False, openwrt_host="router", openwrt_password="test"))
    plugin._send_notification = Mock()
    plugin._backup_executor.openwrt_client = Mock()
    plugin.run_backup_job()
    plugin._backup_executor.openwrt_client.connect.assert_not_called()
    assert plugin._send_notification.call_args.kwargs["success"] is False


def test_dropdown_remove_and_disable(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "StorageHelper", Mock(return_value=Mock(get_storagies=lambda: [])))
    plugin = OpenWrtBackup.__new__(OpenWrtBackup)
    plugin.update_config = Mock()
    plugin.get_data_path = lambda: tmp_path
    first, second = map(storage.field_prefix, ("drive.a", "drive.b"))
    config = {"storage_selection": [second, None], "enable_local_backup": True,
              first+"enabled": True, second+"path": "/custom", second+"keep": 0,
              "enable_webdav": True}
    plugin.init_plugin(config)
    assert not plugin._enable_local_backup
    assert plugin._storage_targets == [{"type": "drive.b", "path": "/custom", "keep_backup_num": 0}]
    plugin.init_plugin(dict(plugin.update_config.call_args.args[0], storage_backup_enable=False))
    assert not plugin._storage_targets and plugin._enable_webdav
    _, defaults = plugin.get_form()
    assert defaults["storage_selection"] == [second]
    assert defaults[second+"path"] == "/custom"
    assert "不可用" in defaults["storage_choices"][1]["title"]
    plugin.init_plugin(dict(plugin.update_config.call_args.args[0], storage_selection=[], storage_backup_enable=True))
    assert not plugin._enable_local_backup and not plugin._storage_targets
