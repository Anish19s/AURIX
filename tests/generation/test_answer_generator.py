
from unittest.mock import MagicMock

from generation.answer_generator import generate_answer


def test_generate_answer():
    client = MagicMock()
    client.models.generate_content.return_value.text = (
        "NVIDIA is expanding its AI infrastructure [E1]."
    )

    context = {
        "query": "How is NVIDIA expanding AI infrastructure?",
        "evidences": [
            {
                "evidence_id": "E1",
                "text": "NVIDIA is expanding its AI infrastructure.",
                "expanded_context": {
                    "sources": [
                        {
                            "source_title": "NVIDIA Report",
                            "source_url": "https://nvidia.com/report"
                        }
                    ]
                }
            }
        ],
        "claims": {
            "C1": {
                "description": "NVIDIA is expanding AI infrastructure."
            }
        },
        "sources": [
            {
                "source_title": "NVIDIA Report",
                "source_url": "https://nvidia.com/report"
            }
        ]
    }

    result = generate_answer(client, context)

    assert result == "NVIDIA is expanding its AI infrastructure [E1]."
    client.models.generate_content.assert_called_once()

    call_kwargs = client.models.generate_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-2.5-flash"
    assert "How is NVIDIA expanding AI infrastructure?" in call_kwargs["contents"]
    assert "E1" in call_kwargs["contents"]


def test_generate_answer_returns_string():
    client = MagicMock()
    client.models.generate_content.return_value.text = "Insufficient evidence."

    context = {
        "query": "What is NVIDIA's revenue?",
        "evidences": [],
        "claims": {},
        "sources": []
    }

    result = generate_answer(client, context)

    assert isinstance(result, str)
    assert result == "Insufficient evidence."
