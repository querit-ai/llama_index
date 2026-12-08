import json
from unittest.mock import patch

import requests
from llama_index.core.tools.tool_spec.base import BaseToolSpec
from llama_index.tools.querit import QueritToolSpec


def test_class() -> None:
    names_of_base_classes = [b.__name__ for b in QueritToolSpec.__mro__]
    assert BaseToolSpec.__name__ in names_of_base_classes


def _response(body, retry_after=None):
    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps(body).encode()
    if retry_after is not None:
        response.headers["Retry-After"] = retry_after
    return response


def test_contents_tool_keeps_partial_statuses_and_omits_unset_options():
    spec = QueritToolSpec(api_key="test-key")
    tool = next(
        tool for tool in spec.to_tool_list() if tool.metadata.name == "get_contents"
    )
    payload = {
        "error_code": 200,
        "search_id": 9007199254740999,
        "results": [{"id": "1", "url": "https://example.com", "content": "Example"}],
        "statuses": [{"id": "2", "status": "failed"}, {"id": "1", "status": "success"}],
    }
    with patch(
        "llama_index.tools.querit.base.requests.post", return_value=_response(payload)
    ) as post:
        result = tool.call(
            urls=["https://example.com", "https://example.org"], extras_meta=False
        )

    assert json.loads(result.content) == payload
    assert post.call_args.args == ("https://api.querit.ai/v1/contents",)
    assert post.call_args.kwargs["json"] == {
        "urls": ["https://example.com", "https://example.org"],
        "extrasMeta": False,
    }
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer test-key"


def test_contents_retries_body_error_and_preserves_final_request_id():
    spec = QueritToolSpec(api_key="test-key")
    responses = [
        _response({"error_code": 503, "search_id": 1}, retry_after="1"),
        _response({"error_code": 403, "search_id": 9007199254740999}),
    ]
    with (
        patch(
            "llama_index.tools.querit.base.requests.post", side_effect=responses
        ) as post,
        patch("llama_index.tools.querit.base.sleep") as sleep,
    ):
        result = spec.get_contents(["https://example.com"])

    assert post.call_count == 2
    sleep.assert_called_once_with(1)
    assert result.endswith("[search_id=9007199254740999]")
