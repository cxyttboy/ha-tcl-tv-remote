"""TCL 电视遥控实体: 电源状态 + 按键(长连接快速响应)."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from homeassistant.components.remote import RemoteEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, CoordinatorEntity

from .const import COMMANDS, CONF_HOST, CONF_MAC, CONF_NAME, DOMAIN
from .const import SCAN_INTERVAL as _POLL_INTERVAL_SEC
from .tcl_client import TclClient

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    client: TclClient = hass.data[DOMAIN][entry.entry_id]
    coordinator = TclPowerCoordinator(hass, client)
    await coordinator.async_config_entry_first_refresh()
    async_add_entities([TclRemoteEntity(entry, client, coordinator)])


class TclPowerCoordinator(DataUpdateCoordinator[bool]):
    """定时探测电视电源状态(短连接, 待机端口关闭即为关)."""

    def __init__(self, hass: HomeAssistant, client: TclClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="tcl_tv_power",
            update_interval=timedelta(seconds=_POLL_INTERVAL_SEC),
        )
        self.client = client

    async def _async_update_data(self) -> bool:
        return await self.hass.async_add_executor_job(self.client.is_online)


class TclRemoteEntity(CoordinatorEntity[TclPowerCoordinator], RemoteEntity):
    _attr_has_entity_name = True
    _attr_name = None

    def __init__(
        self,
        entry: ConfigEntry,
        client: TclClient,
        coordinator: TclPowerCoordinator,
    ) -> None:
        super().__init__(coordinator)
        self._client = client
        self._attr_unique_id = f"{entry.entry_id}_remote"
        mac = entry.data.get(CONF_MAC, "")
        self._mac_addr = mac
        connections = {("mac", mac.upper())} if mac else None
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.data[CONF_HOST])},
            name=entry.data.get(CONF_NAME, "TCL TV"),
            manufacturer="TCL",
            model="LAN Remote",
            connections=connections,
        )

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """尝试唤醒电视: 优先按键(在线时), 否则尝试 WoL 魔法包."""
        if self.is_on:
            await self._send_keys(["power"])
            return

        mac = self._mac_addr or ""
        if mac:
            ok = await self.hass.async_add_executor_job(self._send_wol, mac)
            if ok:
                # 等待电视上线后刷新状态
                await asyncio.sleep(3)
                await self.coordinator.async_request_refresh()
                return
        _LOGGER.warning(
            "电视 %s 处于待机, 局域网协议无法直接开机。请配置 MAC 以使用 WoL, 或使用红外发射器",
            self._client.host,
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send_keys(["power"])

    async def async_send_command(self, command: list[str], **kwargs: Any) -> None:
        await self._send_keys(command)

    async def _send_keys(self, commands: list[str]) -> None:
        ok = await self.hass.async_add_executor_job(self._client.send_keys, list(commands))
        if not ok:
            _LOGGER.warning("向 %s 发送按键失败: %s", self._client.host, commands)
        # 发键后延迟刷新状态(电视响应需要时间)
        asyncio.get_running_loop().call_later(
            1.0, lambda: asyncio.create_task(self.coordinator.async_request_refresh())
        )

    @staticmethod
    def _send_wol(mac: str) -> bool:
        """发送 WoL 魔法包."""
        import re
        import socket

        mac_clean = re.sub(r"[^0-9a-fA-F]", "", mac)
        if len(mac_clean) != 12:
            return False
        mac_bytes = bytes.fromhex(mac_clean)
        magic = b"\xff" * 6 + mac_bytes * 16
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.sendto(magic, ("255.255.255.255", 9))
            sock.close()
            return True
        except OSError:
            return False
