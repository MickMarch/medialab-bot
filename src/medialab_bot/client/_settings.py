from medialab_contracts import API_PREFIX, SettingView, SuiteSettingsResponse

from medialab_bot.client._asking import for_the_bot
from medialab_bot.client._base import _BaseClient


class _SettingsMixin(_BaseClient):
    async def get_settings(self) -> SuiteSettingsResponse | None:
        # For the address of the web page, which everyone may have.
        with for_the_bot():
            data = await self._get(f"{API_PREFIX}/settings")
        return self._parse(SuiteSettingsResponse, data)

    async def set_setting(self, service: str, key: str, value: str) -> SettingView | None:
        data = await self._put(f"{API_PREFIX}/settings/{service}/{key}", json={"value": value})
        return self._parse(SettingView, data)
