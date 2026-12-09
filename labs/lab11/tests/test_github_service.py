from unittest.mock import MagicMock, patch
import github_service


def test_fetch_repository_readme_caps_length_at_4000():
    long_readme = b"A" * 6000
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.encoding = "utf-8"
    mock_response.iter_content.return_value = [long_readme]
    mock_response.__enter__.return_value = mock_response
    mock_response.__exit__.return_value = False

    with patch("github_service.requests.get", return_value=mock_response) as mock_get:
        result = github_service.fetch_repository_readme("https://github.com/octocat/Hello-World")

    mock_get.assert_called_once()
    assert len(result.content) == 4000
