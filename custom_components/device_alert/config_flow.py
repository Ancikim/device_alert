"""device_alert 配置流程。"""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

from .const import (
    CHANNEL_NAMES,
    CHANNELS,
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
)

# 所有通道字段一起展示，必填校验放 async_step_user，避免动态 schema 被 REST 预校验拦截。
def _entities_list(value) -> list[str]:
    if isinstance(value, (list, tuple)):
        return [str(x) for x in value if x]
    if isinstance(value, str):
        return [e.strip() for e in value.split(",") if e.strip()]
    return []


def _with_defaults(data: dict[str, Any], light_entities: list[str] | None = None) -> vol.Schema:
    """渲染第一步表单。entities 用多选实体选择器；为空时默认填入所有 light 实体。"""
    raw_entities = data.get(CONF_ENTITIES)
    if raw_entities:
        entities = _entities_list(raw_entities)
    elif light_entities:
        entities = light_entities
    else:
        entities = []
    return vol.Schema({
        vol.Required(CONF_CHANNEL, default=data.get(CONF_CHANNEL, CH_WECOM_BOT)): vol.In(list(CHANNELS)),
        vol.Optional(CONF_SECRET, default=data.get(CONF_SECRET, "")): str,
        vol.Optional(CONF_WEBHOOK, default=data.get(CONF_WEBHOOK, "")): str,
        vol.Optional(CONF_UIDS, default=data.get(CONF_UIDS, "")): str,
        vol.Optional(CONF_COOLDOWN, default=data.get(CONF_COOLDOWN, 3)): vol.All(vol.Coerce(int), vol.Range(min=0, max=3600)),
        vol.Optional(CONF_ENTITIES, default=entities): selector.EntitySelector(
            selector.EntitySelectorConfig(multiple=True)
        ),
        vol.Optional(CONF_TOPIC, default=data.get(CONF_TOPIC, "device_alert")): str,
    })


def _friendly_name(hass, eid: str) -> str:
    state = hass.states.get(eid)
    if state is not None:
        return str(state.attributes.get("friendly_name") or "")
    return ""


def _names_schema(hass, entities: list[str], existing: dict[str, str] | None) -> vol.Schema:
    """第二步：每个勾选的实体单独一个名称输入框。"""
    existing = existing or {}
    fields = {}
    for eid in entities:
        default = existing.get(eid) or _friendly_name(hass, eid)
        fields[vol.Optional(f"name_{eid}", default=default)] = str
    return vol.Schema(fields)


def _names_from_input(user_input: dict[str, Any]) -> dict[str, str]:
    names: dict[str, str] = {}
    for key, value in (user_input or {}).items():
        if key.startswith("name_") and str(value).strip():
            names[key[5:]] = str(value).strip()
    return names


class DeviceAlertConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._pending: dict[str, Any] = {}

    def _light_entities(self) -> list[str]:
        try:
            return sorted(
                s.entity_id for s in self.hass.states.async_all("light")
            )
        except Exception:
            return []

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            channel = user_input.get(CONF_CHANNEL)
            secret = (user_input.get(CONF_SECRET) or "").strip()
            webhook = (user_input.get(CONF_WEBHOOK) or "").strip()
            uids = (user_input.get(CONF_UIDS) or "").strip()
            if channel in (CH_WECOM_BOT, CH_SERVERCHAN, CH_PUSHPLUS, CH_WXPUSHER) and not secret:
                errors[CONF_SECRET] = "required"
            if channel == CH_WXPUSHER and not uids:
                errors[CONF_UIDS] = "required"
            if channel == CH_GENERIC and not webhook:
                errors[CONF_WEBHOOK] = "required"
            if not errors:
                await self.async_set_unique_id(f"{DOMAIN}_main")
                self._abort_if_unique_id_configured()
                self._pending = user_input
                entities = _entities_list(user_input.get(CONF_ENTITIES))
                return self.async_show_form(
                    step_id="names",
                    data_schema=_names_schema(self.hass, entities, {}),
                    description_placeholders={"count": str(len(entities))},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=_with_defaults(user_input or {}, self._light_entities()),
            errors=errors,
        )

    async def async_step_names(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is None:
            return self.async_abort(reason="flow_cancelled")
        data = {**self._pending, CONF_ENTITY_NAMES: _names_from_input(user_input)}
        channel = data.get(CONF_CHANNEL)
        return self.async_create_entry(
            title=f"设备变动通知 ({CHANNEL_NAMES.get(channel, channel)})", data=data
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return DeviceAlertOptionsFlow(config_entry)


class DeviceAlertOptionsFlow(config_entries.OptionsFlow):
    def __init__(self, entry: config_entries.ConfigEntry) -> None:
        self._entry = entry
        self._pending: dict[str, Any] = {}

    def _light_entities(self) -> list[str]:
        try:
            return sorted(
                s.entity_id for s in self.hass.states.async_all("light")
            )
        except Exception:
            return []

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is not None:
            self._pending = user_input
            entities = _entities_list(user_input.get(CONF_ENTITIES))
            if entities:
                current = {**self._entry.data, **self._entry.options}
                existing = current.get(CONF_ENTITY_NAMES)
                if not isinstance(existing, dict):
                    existing = {}
                return self.async_show_form(
                    step_id="names",
                    data_schema=_names_schema(self.hass, entities, existing),
                    description_placeholders={"count": str(len(entities))},
                )
            return self.async_create_entry(title="", data=user_input)
        current = {**self._entry.data, **self._entry.options}
        return self.async_show_form(
            step_id="init",
            data_schema=_with_defaults(current, self._light_entities()),
        )

    async def async_step_names(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is None:
            return self.async_abort(reason="flow_cancelled")
        data = {**self._pending, CONF_ENTITY_NAMES: _names_from_input(user_input)}
        return self.async_create_entry(title="", data=data)
