import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from .adapters import InfrastructureError


class TestbedClient:
    def __init__(self, base_url, timeout_seconds=15, researcher_token=None):
        self.base_url = base_url.rstrip("/") + "/"
        self.timeout_seconds = timeout_seconds
        self.researcher_token = researcher_token or os.environ.get("DP_TESTBED_RESEARCHER_TOKEN")

    def _request(self, method, path, payload=None):
        url = urljoin(self.base_url, path.lstrip("/"))
        body = json.dumps(payload).encode() if payload is not None else None
        request = Request(url, data=body, method=method)
        request.add_header("Accept", "application/json")
        if self.researcher_token:
            request.add_header("Authorization", f"Bearer {self.researcher_token}")
        if body is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                return response.status, json.loads(response.read().decode())
        except HTTPError as error:
            detail = error.read().decode(errors="replace")
            raise InfrastructureError(f"testbed returned HTTP {error.code} for {method} {url}: {detail}") from error
        except (URLError, TimeoutError) as error:
            raise InfrastructureError(f"testbed request failed for {method} {url}: {error}") from error

    def create_trial(self, payload):
        _status, response = self._request("POST", "/api/trials", payload)
        response["start_url"] = urljoin(self.base_url, response["start_path"].lstrip("/"))
        return response

    def reset_trial(self, trial_id, reason):
        _status, response = self._request(
            "POST", f"/api/trials/{trial_id}/reset", {"reason": reason}
        )
        return response

    def get_truth(self, trial_id):
        _status, response = self._request("GET", f"/api/trials/{trial_id}/truth")
        return response
