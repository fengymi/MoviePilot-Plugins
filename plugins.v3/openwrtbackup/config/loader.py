"""
配置加载模块
负责加载和更新插件配置
"""
from ..backup.storage import load_targets, storage_ref
from typing import Optional
from app.sdk.logging import logger


class ConfigLoader:
    """配置加载器类"""
    
    def __init__(self, plugin_instance):
        """
        初始化配置加载器
        :param plugin_instance: OpenWrtBackup插件实例
        """
        self.plugin = plugin_instance
        self.plugin_name = plugin_instance.plugin_name
    
    def load_config(self, saved_config: Optional[dict] = None):
        """从保存的配置中加载所有配置项"""
        if not saved_config:
            return
        
        # 基本配置
        self.plugin._enabled = bool(saved_config.get("enabled", False))
        self.plugin._cron = str(saved_config.get("cron", "0 3 * * *"))
        self.plugin._onlyonce = bool(saved_config.get("onlyonce", False))
        self.plugin._notify = bool(saved_config.get("notify", False))
        self.plugin._retry_count = int(saved_config.get("retry_count", 3))
        self.plugin._retry_interval = int(saved_config.get("retry_interval", 60))
        
        # OpenWrt连接配置
        self.plugin._openwrt_host = str(saved_config.get("openwrt_host", ""))
        self.plugin._openwrt_username = str(saved_config.get("openwrt_username", "root"))
        self.plugin._openwrt_password = str(saved_config.get("openwrt_password", ""))
        
        # 本地备份配置
        # 保留未启用或暂时离线的账号配置，避免一次性任务回写时丢失。
        self.plugin._storage_config = {k: v for k, v in saved_config.items() if k.startswith("target_")}
        fields = self.plugin._storage_config
        selection = saved_config.get("storage_selection")
        if not isinstance(selection, list):
            # 旧版使用本地开关和独立的账号开关，只在首次迁移时读取。
            selection = ["local"] if saved_config.get("enable_local_backup", True) else []
            selection.extend(k.removesuffix("enabled") for k, v in fields.items() if k.endswith("enabled") and v)
        selection = list(dict.fromkeys(key for key in selection if isinstance(key, str)
                                       and (key == "local" or storage_ref(key))))
        self.plugin._storage_selection = selection
        for key in list(fields):
            if key.endswith("_enabled"):
                del fields[key]
        active = bool(saved_config.get("storage_backup_enable", bool(selection)))
        self.plugin._storage_backup_enable = active
        self.plugin._storage_targets = load_targets(fields, selection) if active else []
        self.plugin._enable_local_backup = active and "local" in self.plugin._storage_selection
        configured_backup_path = str(saved_config.get("backup_path", "")).strip()
        if not configured_backup_path:
            self.plugin._backup_path = str(self.plugin.get_data_path())
            logger.info(f"{self.plugin_name} 备份文件存储路径未配置，使用默认: {self.plugin._backup_path}")
        else:
            self.plugin._backup_path = configured_backup_path
        self.plugin._keep_backup_num = int(saved_config.get("keep_backup_num", 7) or 0)
        
        # WebDAV配置
        self.plugin._enable_webdav = bool(saved_config.get("enable_webdav", False))
        self.plugin._webdav_url = str(saved_config.get("webdav_url", ""))
        self.plugin._webdav_username = str(saved_config.get("webdav_username", ""))
        self.plugin._webdav_password = str(saved_config.get("webdav_password", ""))
        self.plugin._webdav_path = str(saved_config.get("webdav_path", ""))
        self.plugin._webdav_keep_backup_num = int(saved_config.get("webdav_keep_backup_num", 7))

