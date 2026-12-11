# TCL / 雷鸟电视（Home Assistant）

TCL / 雷鸟电视的 Home Assistant 局域网遥控集成，基于 TCL Smart Remote App 使用的局域网协议（UDP 6537 发现 + TCP 6553 控制）。

相比用 `shell_command` 每次启动脚本，本集成长连接复用：握手只做一次，后续按键直接发帧，响应更快。

## 功能

- **遥控实体**：`remote.<电视名称>`，支持全部常用按键
- **电源状态**：每 30 秒通过 TCP 6553 端口探测，开机显示 `on`、待机显示 `off`
- **开机尝试**：配置 MAC 后，`turn_on` 会先发 WoL 魔法包；若电视网卡支持网络唤醒即可开机
- **UI 配置**：设置 → 设备与服务 → 添加集成，可添加多台电视

## 支持按键

`power`、`home`、`menu`、`back`、`up`、`down`、`left`、`right`、`ok`、`vol_up`、`vol_down`、`mute`、`ch_up`、`ch_down`

## 安装

### Marketplace（原 HACS）
1. Marketplace → 集成 → 自定义仓库，添加 `https://github.com/cxyttboy/ha-tcl-tv-remote`
2. 搜索「TCL TV (LAN Remote)」并安装，重启 HA
3. 设置 → 设备与服务 → 添加集成 → 搜索「TCL TV」

### 手动
把 `custom_components/tcl_tv_remote` 复制到 HA 配置目录的 `custom_components/` 下，重启 HA。

## 配置

添加集成时填写：

| 配置项 | 说明 |
|---|---|
| `host` | 电视 IP 地址（必填） |
| `name` | 实体名称，默认 `TCL TV` |
| `mac` | 电视 Wi-Fi MAC（可选，用于 WoL 开机） |

电视处于待机时也可以添加，集成会标记为「[待机]」，开机后状态自动更新。

## 服务调用

```yaml
service: remote.send_command
target:
  entity_id: remote.ke_ting_dian_shi
data:
  command:
    - vol_up
```

开关电源：

```yaml
service: remote.turn_off          # 关机（电视在线时有效）
target:
  entity_id: remote.ke_ting_dian_shi
```

## 仪表盘卡片示例

```yaml
type: button
name: 主页
icon: mdi:home
tap_action:
  action: call-service
  service: remote.send_command
  service_data:
    entity_id: remote.ke_ting_dian_shi
    command: [home]
```

电源状态可用 `tile` 卡片绑定 `remote.<电视名称>`，并加 `toggle` feature。

## 已知限制

- **待机时无法用局域网协议开机**：电视待机后 TCP 6553 端口关闭，`power` 键只能发关机、发不了开机。这是协议本身的限制，不是集成缺陷。
  - 解决办法一：配置 MAC 使用 WoL（取决于电视网卡是否支持网络唤醒）
  - 解决办法二：配一个红外发射器单独控制开关机
- 电视待机时发任何按键都会失败，属正常现象，开机后恢复。
- 若电视要求 AES 加密且 HA 环境缺少 `pycryptodome`，按键会失败；本集成在可用时会自动使用 AES。

## 协议说明

| 项目 | 值 |
|---|---|
| 设备发现 | UDP 6537，冒号分隔明文段 |
| 控制连接 | TCP 6553，4 字节大端长度 + payload |
| 身份包 | `159>>名称>>1>>控制器ID>>1` |
| 按键包 | `149>>按键码` |
| 加密 | 由握响应的 `algorithmType` 决定，`1` 为 AES-128-CBC/PKCS5 |

## 版本

- 1.0.0：首个版本。长连接复用、电源状态探测、WoL 开机尝试、UI 配置多台电视。
