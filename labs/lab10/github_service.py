import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import requests

README_MAX_CHARS = 12_000
_README_MAX_BYTES = README_MAX_CHARS * 4
_REPOSITORY_PART = re.compile(r"^[A-Za-z0-9_.-]+$")


class InvalidGitHubRepository(ValueError):
    pass


class GitHubReadmeNotFound(LookupError):
    pass


class GitHubUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class RepositoryReadme:
    repository: str
    content: str
    truncated: bool


def _parse_repository(repository: str) -> tuple[str, str]:
    value = repository.strip()

    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise InvalidGitHubRepository("Enter a valid GitHub repository URL.") from error
    if (
        parsed.scheme != "https"
        or parsed.hostname != "github.com"
        or parsed.username is not None
        or parsed.password is not None
        or port is not None
        or parsed.query
        or parsed.fragment
    ):
        raise InvalidGitHubRepository("Enter a GitHub repository URL or owner/repository.")

    parts = parsed.path.strip("/").split("/")
    if len(parts) != 2:
        raise InvalidGitHubRepository("Enter a GitHub repository URL or owner/repository.")

    owner, name = parts
    if name.endswith(".git"):
        name = name[:-4]
    if (
        owner in {".", ".."}
        or name in {".", ".."}
        or not _REPOSITORY_PART.fullmatch(owner)
        or not _REPOSITORY_PART.fullmatch(name)
    ):
        raise InvalidGitHubRepository("Enter a valid GitHub owner and repository name.")

    return owner, name


def fetch_repository_readme(repository: str) -> RepositoryReadme:
    owner, name = _parse_repository(repository)
    url = f"https://api.github.com/repos/{owner}/{name}/readme"
    headers = {
        "Accept": "application/vnd.github.raw+json",
        "User-Agent": "SSW-215-Lab10-Portfolio",
    }

    try:
        with requests.get(
            url,
            headers=headers,
            timeout=(3, 10),
            stream=True,
            allow_redirects=False,
        ) as response:
            if response.status_code == 404:
                raise GitHubReadmeNotFound("That public repository or its README was not found.")
            if response.status_code >= 400:
                raise GitHubUnavailable("GitHub could not provide the README. Try again later.")
            if response.status_code != 200:
                raise GitHubUnavailable("GitHub returned an unexpected response. Try again later.")

            content = bytearray()
            truncated = False
            for chunk in response.iter_content(chunk_size=4096):
                if not chunk:
                    continue
                available = _README_MAX_BYTES - len(content)
                if len(chunk) > available:
                    content.extend(chunk[:available])
                    truncated = True
                    break
                content.extend(chunk)

            decoded_readme = bytes(content).decode(response.encoding or "utf-8", errors="replace")
            if len(decoded_readme) > README_MAX_CHARS:
                truncated = True
            readme = decoded_readme[:README_MAX_CHARS]
    except requests.RequestException as error:
        raise GitHubUnavailable("Unable to reach GitHub. Try again later.") from error

    if not readme.strip():
        raise GitHubReadmeNotFound("That public repository does not have a README.")

    return RepositoryReadme(
        repository=f"{owner}/{name}",
        content=readme,
        truncated=truncated,
    )
