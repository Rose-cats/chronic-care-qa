import io
import json
import os
import unittest
from unittest.mock import patch

from generation import generate


ENV = {
    "LLM_BASE_URL": "https://provider.example/v1/",
    "LLM_MODEL": "sample-model",
    "LLM_API_KEY": "test-key",
    "OLLAMA_MODEL": "existing-local-model",
}
CANDIDATES = [
    {"id": "D01", "title": "症状", "text": "症状证据"},
    {"id": "D02", "title": "检查", "text": "检查证据"},
]


class CloudGenerationTests(unittest.TestCase):
    def test_cloud_api_request_and_evidence_selection(self):
        response = {"choices": [{"message": {"content": '{"evidence":["D02"]}'}}]}
        with patch.dict(os.environ, ENV, clear=True):
            with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(response).encode())) as send:
                result = generate("请介绍糖尿病检查", CANDIDATES, [])
        self.assertEqual(result, (["D02"], "API 证据编排（sample-model）", ""))
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, "https://provider.example/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        body = json.loads(request.data)
        self.assertEqual(body["model"], "sample-model")
        self.assertFalse(body["stream"])

    def test_bad_cloud_response_falls_back_to_known_evidence(self):
        for response in [
            {"choices": []},
            {"choices": [{"message": {"content": '{"evidence":["unknown"]}'}}]},
        ]:
            with self.subTest(response=response):
                with patch.dict(os.environ, ENV, clear=True):
                    with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(response).encode())):
                        selected, mode, notice = generate("检查", CANDIDATES, [])
                self.assertEqual((selected, mode), (["D01", "D02"], "证据摘要"))
                self.assertTrue(notice)

    def test_incomplete_cloud_configuration_does_not_connect(self):
        with patch.dict(os.environ, {"LLM_MODEL": "sample-model"}, clear=True):
            with patch("urllib.request.urlopen") as send:
                _, mode, notice = generate("检查", CANDIDATES, [])
        send.assert_not_called()
        self.assertEqual(mode, "证据摘要")
        self.assertIn("配置", notice)
