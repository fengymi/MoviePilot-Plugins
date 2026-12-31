"""按 MoviePilot 存储实例选择和写入 OpenWrt 备份。"""
import re
from pathlib import Path

from app.chain.storage import StorageChain
from app.sdk.logging import logger
from app.sdk.services import StorageHelper


def accounts():
    """只向表单提供实例标识和展示名，旧宿主按类型取首项。"""
    result = {}
    try:
        for item in StorageHelper().get_storagies() or []:
            if not item.type or item.type == "local":
                continue
            ref = str(getattr(item, "id", None) or item.type)
            result.setdefault(ref, f"{item.name or item.type} ({ref})")
    except Exception as err:
        logger.warning(f"读取 MoviePilot 存储列表失败: {err}")
    return result


def field_prefix(ref):
    """避免账号 ID 中的点号被表单当作嵌套路径。"""
    return "target_" + ref.encode().hex() + "_"


def storage_ref(prefix):
    """还原表单中的存储实例标识，忽略损坏的旧字段。"""
    match = re.fullmatch(r"target_([0-9a-f]+)_", prefix)
    if match:
        try:
            return bytes.fromhex(match[1]).decode()
        except ValueError:
            logger.warning("跳过无法识别的存储目标")
    return None


def load_targets(config, selection):
    targets = []
    for prefix in selection:
        ref = storage_ref(prefix)
        if not ref:
            continue
        path = str(config.get(prefix + "path") or "").strip() or "/MoviePilot/openwrt_backups"
        try:
            keep = int(config.get(prefix + "keep", 7))
        except (TypeError, ValueError):
            logger.warning(f"存储 {ref} 保留数量无效，跳过旧备份清理")
            keep = 0
        targets.append({"type": ref, "path": path, "keep_backup_num": max(0, keep)})
    return targets


def upload(target, source: Path, filename: str):
    """上传到选定实例，仅在确认新文件存在后轮替本插件的备份。"""
    ref = target["type"]
    account = StorageHelper().get_storage(ref)
    if not account or str(getattr(account, "id", None) or account.type) != ref:
        raise ValueError("存储实例不存在或已变更")
    chain = StorageChain()
    folder = chain.get_folder(storage=ref, path=Path(target["path"]))
    if not folder or folder.storage != ref:
        raise ValueError("目标目录不可用或存储实例不匹配")
    saved = chain.upload_file(fileitem=folder, path=source, new_name=filename)
    if not saved or saved.storage != ref or saved.name != filename:
        raise OSError("未收到有效的上传回执")
    keep = target["keep_backup_num"]
    if not keep:
        return
    try:
        files = [item for item in chain.list_files(folder) or []
                 if item.storage == ref and item.type == "file"
                 and re.fullmatch(r"backup_\d{8}_\d{6}\.tar\.gz", item.name or "")]
        if not any(item.name == filename for item in files):
            return
        for item in sorted(files, key=lambda f: f.name, reverse=True)[keep:]:
            if item.name < filename and not chain.delete_file(item):
                logger.warning(f"存储 {ref} 清理旧备份失败: {item.name}")
    except Exception as err:
        logger.warning(f"存储 {ref} 已上传，清理旧备份失败: {err}")
