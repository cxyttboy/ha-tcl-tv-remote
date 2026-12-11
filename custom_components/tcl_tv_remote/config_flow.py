"""配置流: 通过 UI 添加 TCL 电视(支持多台)."""

from __future__ import annotations

import asyncio
import socket
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_NAME

from .const import CONF_MAC, CONTROL_PORT, DEFAULT_NAME, DOMAIN


class TclRemoteConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            await self.async_set_unique_id(host)
            self._abort_if_unique_id_configured()

            # 快速探测端口(允许待机关机时添加, 仅提示)
            def _probe() -> bool:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(0.8)
                try:
                    s.connect((host, CONTROL_PORT))
                    return True
                except OSError:
                    return False
                finally:
                    s.close()

            online = await asyncio.get_running_loop().run_in_executor(None, _probe)

            title = user_input.get(CONF_NAME) or DEFAULT_NAME
            data = {
                CONF_HOST: host,
                CONF_NAME: title,
                CONF_MAC: user_input.get(CONF_MAC, ""),
            }
            return self.async_create_entry(
                title=f"{title} ({host})" + ("" if online else " [待机]"),
                data=data,
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
                vol.Optional(CONF_MAC, default=""): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
