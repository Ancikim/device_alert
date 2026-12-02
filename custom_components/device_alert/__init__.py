"""设备变动通知集成。

监听 HA 事件总线的 state_changed，按域过滤后把设备状态变化
聚合成一条中文消息，通过可插拔的 Webhook 通道推送到微信。

只读状态，不操作任何实体。
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    CH_GENERIC,
    CH_PUSHPLUS,
    CH_SERVERCHAN,
    CH_WECOM_BOT,
    CH_WXPUSHER,
    CONF_CHANNEL,
    CONF_COOLDOWN,
    CONF_ENTITIES,
    CONF_ENTITY_NAMES,
    CONF_SECRET,
    CONF_TOPIC,
    CONF_UIDS,
    CONF_WEBHOOK,
    DOMAIN,
    STATE_LABELS,
)

_LOGGER = logging.getLogger(__name__)

FLUSH_SECONDS = 2          # 聚合窗口：2 秒内变化合并成一条
STARTUP_GRACE_SECONDS = 15  # 启动后宽限期，忽略冷启动状态洪水


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    mgr = DeviceAlertManager(hass, entry)
    await mgr.async_start()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = mgr
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    mgr = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if mgr is not None:
        await mgr.async_stop()
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


class DeviceAlertManager:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        opt = {**entry.data, **entry.options}
        self.channel = opt.get(CONF_CHANNEL, CH_WECOM_BOT)
        self.webhook = opt.get(CONF_WEBHOOK, "")
        self.secret = opt.get(CONF_SECRET, "")
        self.uids = opt.get(CONF_UIDS, "")
        self.topic = opt.get(CONF_TOPIC, "device_alert")
        self.cooldown = int(opt.get(CONF_COOLDOWN, 3))
        # 监听白名单：默认为当前所有 light 实体；为空时启动时自动回退到所有灯
        _entities = opt.get(CONF_ENTITIES, [])
        if isinstance(_entities, str):
            _entities = [e.strip() for e in _entities.split(",") if e.strip()]
        if _entities:
            self.entities = set(_entities)
        else:
            self.entities = {
                s.entity_id for s in hass.states.async_all("light")
            }
        # 自定义实体显示名：entity_id -> 推送消息里显示的名称
        _names = opt.get(CONF_ENTITY_NAMES, "")
        self.entity_names: dict[str, str] = {}
        if isinstance(_names, dict):
            self.entity_names = {
                str(k).strip(): str(v).strip()
                for k, v in _names.items() if str(k).strip() and str(v).strip()
            }
        else:
            for pair in str(_names or "").replace("\n", ",").split(","):
                if "=" in pair:
                    k, v = pair.split("=", 1)
                    if k.strip() and v.strip():
                        self.entity_names[k.strip()] = v.strip()
        self._pending: dict[str, tuple[str, str]] = {}
        self._last_sent: dict[str, datetime] = {}
        self._started_at = datetime.now()
        self._unsub_event = None
        self._unsub_timer = None

    async def async_start(self) -> None:
        self._unsub_event = self.hass.bus.async_listen("state_changed", self._on_state_changed)
        self._unsub_timer = async_track_time_interval(
            self.hass, self._flush, timedelta(seconds=FLUSH_SECONDS)
        )
        _LOGGER.info(
            "device_alert 已启动 channel=%s entities=%d cooldown=%ss",
            self.channel, len(self.entities), self.cooldown,
        )

    async def async_stop(self) -> None:
        if self._unsub_event:
            self._unsub_event()
        if self._unsub_timer:
            self._unsub_timer()
        await self._flush()

    @callback
    def _on_state_changed(self, event: Event) -> None:
        # 启动宽限期内忽略，避免冷启动 unavailable→state 洪水
        if (datetime.now() - self._started_at).total_seconds() < STARTUP_GRACE_SECONDS:
            return
        eid = event.data.get("entity_id", "")
        if "." not in eid:
            return
        if eid not in self.entities:
            return
        old = event.data.get("old_state")
        new = event.data.get("new_state")
        if old is None or new is None:  # 实体创建/删除
            return
        o_state, n_state = old.state, new.state
        if o_state == n_state:  # 仅属性变化
            return
        if {o_state, n_state} <= {"unknown", "unavailable"}:
            return
        now = datetime.now()
        last = self._last_sent.get(eid)
        if last and (now - last).total_seconds() < self.cooldown:
            return
        name = self.entity_names.get(eid) or new.attributes.get("friendly_name") or eid
        self._pending[eid] = (name, n_state)
        self._last_sent[eid] = now

    async def _flush(self, _now=None) -> None:
        if not self._pending:
            return
        items = list(self._pending.items())
        self._pending.clear()
        lines = []
        pairs = []
        for _eid, (name, state) in items:
            label = STATE_LABELS.get(state.lower(), state)
            pairs.append((name, label))
            lines.append(f"· {name}：{label}")
        if not lines:
            return
        # 标题直接显示变化内容（微信通知卡片只显示标题，不必点进详情）
        if len(pairs) == 1:
            title = f"{pairs[0][0]} {pairs[0][1]}"
        else:
            title = f"{pairs[0][0]} {pairs[0][1]} 等{len(pairs)}项"
        content = f"【设备变动 {datetime.now():%H:%M:%S}】\n" + "\n".join(lines)
        await self._send(title, content)

    async def _send(self, title: str, content: str) -> bool:
        session = async_get_clientsession(self.hass)
        try:
            if self.channel == CH_WECOM_BOT:
                url = f"https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={self.secret}"
                payload = {"msgtype": "text", "text": {"content": content}}
                r = await session.post(url, json=payload)
            elif self.channel == CH_SERVERCHAN:
                key = self.secret.strip("/").rsplit("/", 1)[-1]
                url = f"https://sctapi.ftqq.com/{key}.send"
                r = await session.post(url, data={"title": title, "desp": content})
            elif self.channel == CH_PUSHPLUS:
                url = "https://www.pushplus.plus/send"
                payload = {"token": self.secret, "title": title, "content": content, "template": "txt"}
                r = await session.post(url, json=payload)
            elif self.channel == CH_WXPUSHER:
                url = "https://wxpusher.zjiecode.com/api/send/message"
                uids = [u.strip() for u in self.uids.split(",") if u.strip()]
                payload = {
                    "appToken": self.secret, "content": content,
                    "summary": title, "contentType": 1, "uids": uids,
                }
                r = await session.post(url, json=payload)
            elif self.channel == CH_GENERIC:
                if not self.webhook:
                    _LOGGER.warning("通用 Webhook 未填写 URL")
                    return False
                payload = {"title": title, "content": content}
                r = await session.post(self.webhook, json=payload)
            else:
                _LOGGER.warning("未知通道: %s", self.channel)
                return False
            text = await r.text()
            _LOGGER.debug("device_alert 推送成功 [%s]: %s", self.channel, text[:200])
            return True
        except Exception as exc:  # noqa: BLE001
            _LOGGER.warning("device_alert 推送失败 [%s]: %s", self.channel, exc)
            return False

    async def async_send_test(self) -> bool:
        """发送测试消息（供测试服务/按钮调用），不触碰任何实体。"""
        content = "【设备变动通知 · 测试】\n· 客厅大灯：打开\n· 多开门冰箱 冷藏门状态：打开\n· 抽油烟机 电源：打开"
        return await self._send("设备变动通知", content)
