from actions.code_helper import _HybridCodeModel


class _Remote:
    def generate_content(self, contents):
        class Response:
            text = "REMOTE"
        return Response()


def test_hybrid_model_delegates_image_prompts_to_remote():
    model = _HybridCodeModel(_Remote())
    assert model.remote_model is not None
    assert model.generate_content([{"text": "image prompt"}]).text == "REMOTE"
