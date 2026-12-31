from unittest.mock import Mock

from app.plugins.updatewechatip import UpdateWeChatIp, UpdateLogDto
from app.schemas.types import MessageType


def test_failed_notice_retries_then_throttles():
    plugin = UpdateWeChatIp.__new__(UpdateWeChatIp)
    state = {}
    plugin.get_data = state.get
    plugin.save_data = state.__setitem__
    plugin._enabled = plugin._is_login = True
    plugin._wwrtx_sid = None
    plugin.post_message = Mock(side_effect=[RuntimeError("offline"), None])
    plugin.check()
    assert "last_notify" not in state["FailState"]
    plugin.check()
    assert state["FailState"]["last_notify"]
    plugin.check()
    assert plugin.post_message.call_count == 2
    assert plugin.post_message.call_args.kwargs["mtype"] == MessageType.Plugin


def test_update_uses_plugin_routing():
    plugin = UpdateWeChatIp.__new__(UpdateWeChatIp)
    plugin.post_message = Mock()
    plugin._notify_ip_update([UpdateLogDto(True, "1.2.3.4", "app", "")], ["1.2.3.4"])
    assert plugin.post_message.call_args.kwargs["mtype"] == MessageType.Plugin
    assert "channel" not in plugin.post_message.call_args.kwargs
