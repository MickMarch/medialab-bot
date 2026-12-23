from medialab_contracts import API_PREFIX

from medialab_bot.client._base import _BaseClient
from medialab_bot.schemas.jobs import JobsResponse, JobView


class _JobsMixin(_BaseClient):
    async def list_jobs(self, status: str | None = None) -> JobsResponse | None:
        params = {"status": status} if status else None
        data = await self._get(f"{API_PREFIX}/jobs", params=params)
        return self._parse(JobsResponse, data)

    async def retry_job(self, job_id: str) -> JobView | None:
        # The gateway re-enters the worker from the last good state and returns
        # the updated job (not wrapped in a status envelope).
        data = await self._post(f"{API_PREFIX}/jobs/{job_id}/retry")
        return self._parse(JobView, data)

    async def dismiss_job(self, job_id: str) -> JobView | None:
        # Closes a flagged job without touching files; returns the updated job.
        data = await self._post(f"{API_PREFIX}/jobs/{job_id}/dismiss")
        return self._parse(JobView, data)
