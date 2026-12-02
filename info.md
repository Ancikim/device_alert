# 设备变动通知 Device Alert

监听 Home Assistant 设备状态变化，聚合成中文消息推送到微信（PushPlus / Server酱 / 企业微信群机器人 / WxPusher / 通用 Webhook）。

- 通知标题直接显示「客厅大灯 打开」，一眼可见。
- 实体白名单勾选，只通知你关心的设备（默认全选灯光）。
- 2 秒聚合 + 冷却防抖 + 启动 15 秒宽限，不刷屏。
- 只读状态，绝不控制任何设备。

安装：HACS 自定义仓库添加 `https://github.com/Ancikim/device_alert`，或手动复制 `custom_components/device_alert/` 后重启 HA，再在「添加集成」里搜索「设备变动通知」。

详细用法见仓库 README：https://github.com/Ancikim/device_alert
