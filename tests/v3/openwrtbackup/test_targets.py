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
    for ref in ("one", "two"):
        field = storage.field_prefix(ref)+"enabled"
        assert field in str(form) and field in defaults
        assert plugin.update_config.call_args.args[0][field]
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
