from medialab_contracts import API_PREFIX, SuiteSettingsResponse

from medialab_bot.client._base import _BaseClient


class _SettingsMixin(_BaseClient):
    async def get_settings(self) -> SuiteSettingsResponse | None:
        data = await self._get(f"{API_PREFIX}/settings")
        return self._parse(SuiteSettingsResponse, data)
