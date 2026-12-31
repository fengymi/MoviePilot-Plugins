from unittest.mock import Mock

from app.plugins.updatewechatip import UpdateWeChatIp


A, B, C = "115.196.75.164", "172.71.124.68", "60.186.48.252"


def make_plugin(mode, limit=3):
    plugin = UpdateWeChatIp.__new__(UpdateWeChatIp)
    plugin._ip_update_mode = mode
    plugin._ip_history_limit = limit
    plugin._se = Mock()
    plugin._se.post_res.return_value = Mock(status_code=200, text="{}", json=Mock(return_value={}))
    plugin._get_corp_app_v2 = Mock(return_value={"app": {"white_ip_list": {"ip": [A, B, C]}}})
    plugin.store = {}
    plugin.get_data = lambda key: plugin.store.get(key)
    plugin.save_data = Mock(side_effect=lambda key, value: plugin.store.update({key: value}))
    plugin.post_message = Mock()
    return plugin


def test_same_members_skip_write_history_and_notification():
    for mode in ("overwrite", "append", "rolling"):
        plugin = make_plugin(mode)
        plugin._enabled = plugin._is_login = True
        plugin._party_cache = Mock(return_value=True)
        plugin._app_id = "app"
        plugin.get_ip_from_url = Mock(return_value=A)
        plugin._resolve_ddns_domains = Mock(return_value=[B, C, A])
        plugin.check()
        plugin.check()
        plugin._se.post_res.assert_not_called()
        assert plugin._UpdateLogKey not in plugin.store
        plugin.post_message.assert_not_called()


def test_rolling_existing_ip_and_eviction():
    plugin = make_plugin("rolling")
    assert plugin._sync_ips(["app"], [A]) == []
    plugin._se.post_res.assert_not_called()
    rows = plugin._sync_ips(["app"], ["192.0.2.1"])
    assert rows[0].display_ip == f"{A},{B},{C} -> {C},{A},192.0.2.1"
    plugin._se.post_res.assert_called_once()


def test_limit_reduction_and_overwrite_remove_surplus():
    for mode in ("rolling", "overwrite"):
        plugin = make_plugin(mode, limit=2)
        rows = plugin._sync_ips(["app"], [B, C])
        assert rows[0].new_ip == f"{B},{C}"


def test_restart_and_remote_reordering_keep_last_seen():
    plugin = make_plugin("rolling")
    plugin._sync_ips(["app"], [C])
    plugin._sync_ips(["app"], [B])
    plugin._sync_ips(["app"], [A])
    plugin._sync_ips(["app"], [C])
    plugin._se.post_res.assert_not_called()

    restarted = make_plugin("rolling")
    restarted.store = plugin.store.copy()
    restarted._get_corp_app_v2.return_value["app"]["white_ip_list"]["ip"] = [C, A, B]
    rows = restarted._sync_ips(["app"], ["192.0.2.1"])
    assert rows[0].new_ip == f"{A},{C},192.0.2.1"


def test_success_and_failure_have_independent_histories():
    plugin = make_plugin("rolling")
    plugin._sync_ips(["a"], [A])
    plugin._sync_ips(["b"], [B])
    previous = plugin.store["RollingHistory:b"].copy()
    plugin._se.post_res.return_value.json.side_effect = [{}, {"errCode": -4}]
    rows = plugin._sync_ips(["a", "b"], ["192.0.2.1"])
    assert rows[0].status and rows[0].new_ip == f"{C},{A},192.0.2.1"
    assert not rows[1].status and rows[1].new_ip == f"{C},{B},192.0.2.1"
    assert plugin.store["RollingHistory:b"] == previous
    assert plugin.store["RollingHistory:a"][-1]["ip"] == "192.0.2.1"


def test_removed_remote_address_is_not_restored():
    plugin = make_plugin("rolling")
    plugin._sync_ips(["app"], [A])
    plugin._get_corp_app_v2.return_value["app"]["white_ip_list"]["ip"] = [C, B]
    rows = plugin._sync_ips(["app"], ["192.0.2.1"])
    assert rows[0].new_ip == f"{B},{C},192.0.2.1"


def test_current_ips_exceed_limit():
    plugin = make_plugin("rolling", limit=2)
    rows = plugin._sync_ips(["app"], [A, B, C])
    assert rows[0].new_ip == f"{B},{C}"
