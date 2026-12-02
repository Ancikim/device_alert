"""device_alert 常量定义。"""
from __future__ import annotations

DOMAIN = "device_alert"

# 配置键
CONF_CHANNEL = "channel"
CONF_WEBHOOK = "webhook_url"
CONF_SECRET = "secret"
CONF_UIDS = "uids"
CONF_TOPIC = "topic"
CONF_COOLDOWN = "cooldown"
CONF_ENTITIES = "entities"
CONF_ENTITY_NAMES = "entity_names"
CONF_ONLY_BINARY = "only_binary"

# 推送通道
CH_WECOM_BOT = "wecom_bot"       # 企业微信群机器人 Webhook
CH_SERVERCHAN = "serverchan"     # Server酱 Turbo
CH_PUSHPLUS = "pushplus"         # PushPlus
CH_WXPUSHER = "wxpusher"         # WxPusher
CH_GENERIC = "generic"           # 通用 JSON Webhook
CHANNELS = [CH_WECOM_BOT, CH_SERVERCHAN, CH_PUSHPLUS, CH_WXPUSHER, CH_GENERIC]

CHANNEL_NAMES = {
    CH_WECOM_BOT: "企业微信群机器人",
    CH_SERVERCHAN: "Server酱 (微信)",
    CH_PUSHPLUS: "PushPlus (微信)",
    CH_WXPUSHER: "WxPusher (微信)",
    CH_GENERIC: "通用 Webhook",
}

# 设备状态中文映射
STATE_LABELS = {
    "on": "打开", "off": "关闭",
    "open": "打开", "closed": "关闭", "opening": "正在打开", "closing": "正在关闭",
    "locked": "已上锁", "unlocked": "已解锁", "opening": "开门中",
    "home": "回家", "not_home": "离家",
    "playing": "开始播放", "paused": "已暂停", "stopped": "已停止", "idle": "空闲中",
    "heat": "制热", "cool": "制冷", "auto": "自动", "dry": "除湿", "fan_only": "送风",
    "cleaning": "清扫中", "docked": "回充座", "returning": "返回充电",
    "motion": "检测到移动", "no_motion": "移动结束", "occupancy": "有人", "no_occupancy": "无人",
    "connected": "已连接", "disconnected": "已断开",
    "charging": "充电中", "discharging": "放电中",
}

# 状态域后缀 → 中文（冰箱门等长实体名的可读化）
DOMAIN_LABELS = {}
