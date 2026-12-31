import logging
from typing import Self, TypeVar

import httpx
from medialab_contracts import API_KEY_HEADER
from pydantic import BaseModel, ValidationError

from medialab_bot.client._asking import say_who, stop_when_refused
from medialab_bot.schemas.errors import GatewayError

logger = logging.getLogger(__name__)

ModelT = TypeVar("ModelT", bound=BaseModel)


class _BaseClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        torrent_search_timeout: float = 30.0,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={API_KEY_HEADER: api_key},
            event_hooks={"request": [say_who], "response": [stop_when_refused]},
        )
        self._torrent_search_timeout = torrent_search_timeout

    async def _get(
        self, path: str, params: dict | None = None, timeout: float | None = None
    ) -> dict | None:
        try:
            response = await self._http.get(path, params=params or {}, timeout=timeout)
            if response.status_code != httpx.codes.OK:
                logger.warning("GET %s returned %d", path, response.status_code)
                return None
            return response.json()
        except httpx.TimeoutException:
            logger.warning("GET %s timed out", path)
            return None
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("GET %s failed with network error", path)
            return None
        except ValueError:
            logger.error("GET %s returned non-JSON response", path)
            return None

    async def _post(
        self,
        path: str,
        json: dict | None = None,
        expected_status: int = 200,
        timeout: float | None = None,
    ) -> dict | None:
        try:
            response = await self._http.post(path, json=json or {}, timeout=timeout)
            if response.status_code != expected_status:
                logger.warning("POST %s returned %d", path, response.status_code)
                return None
            return response.json()
        except httpx.TimeoutException:
            logger.warning("POST %s timed out", path)
            return None
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("POST %s failed with network error", path)
            return None
        except ValueError:
            logger.error("POST %s returned non-JSON response", path)
            return None

    async def _post_or_error(
        self,
        path: str,
        json: dict | None = None,
        expected_status: int = 200,
        timeout: float | None = None,
    ) -> dict | GatewayError | None:
        """``_post`` that keeps a refusal: a non-expected status whose body is
        the error envelope comes back as ``GatewayError``. Transport failure,
        non-JSON and an envelope that does not parse are still ``None``."""
        try:
            response = await self._http.post(path, json=json or {}, timeout=timeout)
            body = response.json()
        except httpx.TimeoutException:
            logger.warning("POST %s timed out", path)
            return None
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("POST %s failed with network error", path)
            return None
        except ValueError:
            logger.error("POST %s returned non-JSON response", path)
            return None
        if response.status_code == expected_status:
            return body
        logger.warning("POST %s returned %d", path, response.status_code)
        return self._parse_error(response.status_code, body)

    @staticmethod
    def _parse_error(status_code: int, body: object) -> GatewayError | None:
        if not isinstance(body, dict):
            return None
        try:
            return GatewayError.model_validate({**body, "status_code": status_code})
        except ValidationError:
            return None

    async def _delete(self, path: str, timeout: float | None = None) -> dict | None:
        try:
            response = await self._http.delete(path, timeout=timeout)
            if response.status_code != httpx.codes.OK:
                logger.warning("DELETE %s returned %d", path, response.status_code)
                return None
            return response.json()
        except httpx.TimeoutException:
            logger.warning("DELETE %s timed out", path)
            return None
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("DELETE %s failed with network error", path)
            return None
        except ValueError:
            logger.error("DELETE %s returned non-JSON response", path)
            return None

    async def _put(self, path: str, json: dict, timeout: float | None = None) -> dict | None:
        try:
            response = await self._http.put(path, json=json, timeout=timeout)
            if response.status_code != httpx.codes.OK:
                logger.warning("PUT %s returned %d", path, response.status_code)
                return None
            return response.json()
        except httpx.TimeoutException:
            logger.warning("PUT %s timed out", path)
            return None
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("PUT %s failed with network error", path)
            return None
        except ValueError:
            logger.error("PUT %s returned non-JSON response", path)
            return None

    async def _post_no_content(self, path: str, json: dict, timeout: float | None = None) -> bool:
        """POST that expects 204 and no body; True on success."""
        try:
            response = await self._http.post(path, json=json, timeout=timeout)
        except httpx.TimeoutException:
            logger.warning("POST %s timed out", path)
            return False
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("POST %s failed with network error", path)
            return False
        if response.status_code != httpx.codes.NO_CONTENT:
            logger.warning("POST %s returned %d", path, response.status_code)
            return False
        return True

    async def _delete_no_content(self, path: str, timeout: float | None = None) -> bool:
        """DELETE that expects 204 and no body; True on success."""
        try:
            response = await self._http.delete(path, timeout=timeout)
        except httpx.TimeoutException:
            logger.warning("DELETE %s timed out", path)
            return False
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("DELETE %s failed with network error", path)
            return False
        if response.status_code != httpx.codes.NO_CONTENT:
            logger.warning("DELETE %s returned %d", path, response.status_code)
            return False
        return True

    async def _put_no_content(self, path: str, timeout: float | None = None) -> bool:
        """PUT without a body that expects 204; True on success."""
        try:
            response = await self._http.put(path, timeout=timeout)
        except httpx.TimeoutException:
            logger.warning("PUT %s timed out", path)
            return False
        except (httpx.ConnectError, httpx.HTTPError):
            logger.warning("PUT %s failed with network error", path)
            return False
        if response.status_code != httpx.codes.NO_CONTENT:
            logger.warning("PUT %s returned %d", path, response.status_code)
            return False
        return True

    @staticmethod
    def _parse(model: type[ModelT], data: dict | None) -> ModelT | None:
        if data is None:
            return None
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            # Without the input: it can hold the title of someone's download.
            problems = exc.errors(include_input=False, include_url=False, include_context=False)
            logger.error("Failed to parse %s: %s", model.__name__, problems)
            return None
        except TypeError as exc:
            logger.error("Failed to parse %s: %s", model.__name__, exc)
            return None

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()
