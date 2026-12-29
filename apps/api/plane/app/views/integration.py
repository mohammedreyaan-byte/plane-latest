# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Token-based GitHub and GitLab connection and repository-link endpoints.

This module complements ``gmc_features.py`` (OAuth provider connections) with
personal access token connections, repository links and read-only GitHub pull
requests. Tokens are validated against the provider, encrypted before storage,
and never returned to clients. Workspace admins connect accounts; project
members can list repositories and link one repository to their project.
"""

import os
import re
from urllib.parse import quote, urlsplit

import requests
from django.core.cache import cache
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE, allow_permission
from plane.db.models import (
    APIToken,
    GithubRepository,
    GithubRepositorySync,
    GitlabProjectSync,
    Integration,
    Issue,
    Project,
    ProjectMember,
    User,
    Workspace,
    WorkspaceIntegration,
    WorkspaceMember,
)
from plane.license.utils.encryption import decrypt_data, encrypt_data
from plane.license.utils.instance_value import get_configuration_value

from .base import BaseAPIView

GITHUB_API_BASE = "https://api.github.com"
GITHUB_API_VERSION = "2022-11-28"
GITHUB_TOKEN_URL = "https://github.com/settings/tokens"
GITLAB_TOKEN_URL = "https://gitlab.com/-/user_settings/personal_access_tokens"
PROVIDER_LABELS = {"github": "GitHub", "gitlab": "GitLab"}
TOKEN_MAX_LENGTH = 500
REQUEST_TIMEOUT = (10, 30)
REPO_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
PAGE_MAX = 10000
PR_PAGE_SIZE = 30
PR_CACHE_SECONDS = 120
PR_BODY_MATCH_CHARS = 2000
GITLAB_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$")
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
MAX_LINKED_PRS_PER_ITEM = 20


class ProviderError(Exception):
    def __init__(self, message, status_code=status.HTTP_502_BAD_GATEWAY):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _provider_response(url, headers, provider_name, params=None):
    try:
        response = requests.get(url, headers=headers, params=params, timeout=REQUEST_TIMEOUT)
    except requests.Timeout:
        raise ProviderError(f"{provider_name} did not respond in time. Try again.")
    except requests.RequestException:
        raise ProviderError(f"Could not connect to {provider_name}. Check the server network connection.")

    if response.status_code in (401, 403):
        raise ProviderError(
            f"The {provider_name} token is invalid, expired, or does not have permission. Check the token and try again.",
            status.HTTP_400_BAD_REQUEST,
        )
    if response.status_code == 404:
        raise ProviderError(
            f"The {provider_name} item was not found or is not accessible with the saved token.",
            status.HTTP_404_NOT_FOUND,
        )
    if response.status_code == 429:
        raise ProviderError(f"{provider_name} rate limit reached. Try again later.", status.HTTP_429_TOO_MANY_REQUESTS)
    if response.status_code >= 500:
        raise ProviderError(f"{provider_name} is temporarily unavailable. Try again shortly.")
    if response.status_code >= 400:
        raise ProviderError(
            f"{provider_name} rejected the request. Check the token permissions and try again.",
            status.HTTP_400_BAD_REQUEST,
        )
    return response


def _response_json(response, provider_name):
    try:
        return response.json()
    except ValueError:
        raise ProviderError(f"{provider_name} returned an unreadable response. Try again.")


def _github_headers(token):
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": GITHUB_API_VERSION,
        "User-Agent": "GMC-Jira",
    }


def _gitlab_headers(token):
    return {"PRIVATE-TOKEN": token, "Accept": "application/json", "User-Agent": "GMC-Jira"}


def _gitlab_base_url():
    try:
        configured = get_configuration_value(
            [{"key": "GITLAB_HOST", "default": os.environ.get("GITLAB_HOST", "https://gitlab.com")}]
        )[0]
    except Exception:
        configured = os.environ.get("GITLAB_HOST", "https://gitlab.com")
    value = (configured or "https://gitlab.com").strip().rstrip("/")
    parts = urlsplit(value)
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        raise ProviderError(
            "GitLab host is not configured correctly. Ask the instance admin to check God Mode settings.",
            status.HTTP_400_BAD_REQUEST,
        )
    return f"{parts.scheme}://{parts.netloc}{parts.path}".rstrip("/")


def _validate_github_token(token):
    response = _provider_response(f"{GITHUB_API_BASE}/user", _github_headers(token), "GitHub")
    data = _response_json(response, "GitHub")
    login = data.get("login") if isinstance(data, dict) else None
    if not isinstance(login, str) or not login.strip():
        raise ProviderError("GitHub did not return account details for this token.")
    name = data.get("name")
    return {
        "provider": "github",
        "account_login": login.strip()[:200],
        "account_name": (name if isinstance(name, str) and name.strip() else login.strip())[:200],
    }


def _validate_gitlab_token(token):
    base = _gitlab_base_url()
    response = _provider_response(f"{base}/api/v4/user", _gitlab_headers(token), "GitLab")
    data = _response_json(response, "GitLab")
    username = data.get("username") if isinstance(data, dict) else None
    if not isinstance(username, str) or not username.strip():
        raise ProviderError("GitLab did not return account details for this token.")
    name = data.get("name")
    return {
        "provider": "gitlab",
        "account_login": username.strip()[:200],
        "account_name": (name if isinstance(name, str) and name.strip() else username.strip())[:200],
        "host": base,
    }


def _normalize_github_repo(data):
    if not isinstance(data, dict):
        raise ProviderError("GitHub returned an unreadable repository list. Try again.")
    repo_id = data.get("id")
    name = data.get("name")
    owner_data = data.get("owner") if isinstance(data.get("owner"), dict) else {}
    owner = owner_data.get("login")
    url = data.get("html_url")
    if (
        isinstance(repo_id, bool)
        or not isinstance(repo_id, int)
        or not isinstance(name, str)
        or not REPO_NAME_RE.fullmatch(name)
        or not isinstance(owner, str)
        or not REPO_NAME_RE.fullmatch(owner)
        or not isinstance(url, str)
        or not url.startswith(("https://", "http://"))
    ):
        raise ProviderError("GitHub returned repository data with an unexpected format. Try again.")
    return {
        "id": repo_id,
        "name": name,
        "full_name": f"{owner}/{name}",
        "owner": {"login": owner},
        "html_url": url,
        "private": bool(data.get("private")),
        "default_branch": data.get("default_branch") if isinstance(data.get("default_branch"), str) else None,
    }


def _list_github_repositories(token, page):
    response = _provider_response(
        f"{GITHUB_API_BASE}/user/repos",
        _github_headers(token),
        "GitHub",
        params={
            "per_page": 100,
            "page": page,
            "sort": "updated",
            "affiliation": "owner,collaborator,organization_member",
        },
    )
    data = _response_json(response, "GitHub")
    if not isinstance(data, list):
        raise ProviderError("GitHub returned an unreadable repository list. Try again.")
    repositories = [_normalize_github_repo(item) for item in data[:100]]
    total_count = len(repositories)
    link = getattr(response, "headers", {}).get("Link", "") if hasattr(response, "headers") else ""
    match = re.search(r'[?&]page=(\d+)>;\s*rel="last"', link or "")
    if match:
        total_count = int(match.group(1)) * 100
    return {"repositories": repositories, "total_count": total_count}


def _clean_text(value, limit):
    if not isinstance(value, str):
        return ""
    return CONTROL_CHARS.sub("", value).strip()[:limit]


def _github_web_url(url):
    if not isinstance(url, str) or len(url) > 500:
        raise ProviderError("GitHub returned pull request data with an unexpected format. Try again.")
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname != "github.com"
        or parts.username
        or parts.password
        or parts.port
        or parts.query
        or parts.fragment
    ):
        raise ProviderError("GitHub returned pull request data with an unexpected format. Try again.")
    return url


def _safe_timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value):
        return None
    return value


def _normalize_github_pull_request(data):
    if not isinstance(data, dict):
        raise ProviderError("GitHub returned an unreadable pull request list. Try again.")
    number = data.get("number")
    title = _clean_text(data.get("title"), 300)
    if isinstance(number, bool) or not isinstance(number, int) or number <= 0 or not title:
        raise ProviderError("GitHub returned pull request data with an unexpected format. Try again.")
    author_data = data.get("user") if isinstance(data.get("user"), dict) else {}
    author = _clean_text(author_data.get("login"), 100) or "unknown"
    url = _github_web_url(data.get("html_url"))
    state = data.get("state") if data.get("state") in ("open", "closed") else "unknown"
    merged_at = _safe_timestamp(data.get("merged_at"))
    if merged_at:
        state = "merged"
    head = data.get("head") if isinstance(data.get("head"), dict) else {}
    base = data.get("base") if isinstance(data.get("base"), dict) else {}
    source_branch = _clean_text(head.get("ref"), 200)
    target_branch = _clean_text(base.get("ref"), 200)
    body = _clean_text(data.get("body"), PR_BODY_MATCH_CHARS)
    return {
        "number": number,
        "title": title,
        "state": state,
        "draft": bool(data.get("draft")),
        "author": author,
        "url": url,
        "source_branch": source_branch,
        "target_branch": target_branch,
        "created_at": _safe_timestamp(data.get("created_at")),
        "updated_at": _safe_timestamp(data.get("updated_at")),
        "merged_at": merged_at,
        "_match_text": f"{title}\n{body}\n{source_branch}".lower(),
    }


def _list_github_pull_requests(token, owner, name, page):
    if (
        not isinstance(owner, str)
        or not REPO_NAME_RE.fullmatch(owner)
        or not isinstance(name, str)
        or not REPO_NAME_RE.fullmatch(name)
    ):
        raise ProviderError("The linked GitHub repository is not valid. Link it again.", status.HTTP_400_BAD_REQUEST)
    response = _provider_response(
        f"{GITHUB_API_BASE}/repos/{quote(owner, safe='')}/{quote(name, safe='')}/pulls",
        _github_headers(token),
        "GitHub",
        params={
            "state": "all",
            "sort": "updated",
            "direction": "desc",
            "per_page": PR_PAGE_SIZE,
            "page": page,
        },
    )
    data = _response_json(response, "GitHub")
    if not isinstance(data, list):
        raise ProviderError("GitHub returned an unreadable pull request list. Try again.")
    return [_normalize_github_pull_request(item) for item in data[:PR_PAGE_SIZE]]


def _workspace_github_pull_requests(workspace_integration, repository, page):
    """Recent pull requests for one linked repository, cached briefly."""
    cache_key = f"github-prs:{workspace_integration.id}:{repository.repository_id}:{page}"
    try:
        cached = cache.get(cache_key)
    except Exception:
        cached = None
    if isinstance(cached, list):
        return [dict(item) for item in cached if isinstance(item, dict)]
    token = _get_token(workspace_integration, "GitHub")
    items = _list_github_pull_requests(token, repository.owner, repository.name, page)
    try:
        cache.set(cache_key, items, PR_CACHE_SECONDS)
    except Exception:
        pass
    return items


def _get_github_repository(token, owner, name):
    if not isinstance(owner, str) or not REPO_NAME_RE.fullmatch(owner) or not isinstance(name, str) or not REPO_NAME_RE.fullmatch(name):
        raise ProviderError("Choose a valid GitHub repository.", status.HTTP_400_BAD_REQUEST)
    response = _provider_response(
        f"{GITHUB_API_BASE}/repos/{quote(owner, safe='')}/{quote(name, safe='')}",
        _github_headers(token),
        "GitHub",
    )
    return _normalize_github_repo(_response_json(response, "GitHub"))


def _normalize_gitlab_project(data):
    if not isinstance(data, dict):
        raise ProviderError("GitLab returned an unreadable project list. Try again.")
    project_id = data.get("id")
    path = data.get("path_with_namespace")
    name = data.get("name")
    web_url = data.get("web_url")
    namespace_data = data.get("namespace") if isinstance(data.get("namespace"), dict) else {}
    owner = namespace_data.get("full_path") or namespace_data.get("path")
    if not isinstance(owner, str) or not owner.strip():
        owner = "/".join(str(path).split("/")[:-1]) or str(path)
    if (
        isinstance(project_id, bool)
        or not isinstance(project_id, int)
        or not isinstance(path, str)
        or not path.strip()
        or not isinstance(name, str)
        or not name.strip()
        or not isinstance(web_url, str)
        or not web_url.startswith(("https://", "http://"))
    ):
        raise ProviderError("GitLab returned project data with an unexpected format. Try again.")
    owner = owner.strip()
    if len(owner) > 500 or len(path) > 500 or len(name) > 500:
        raise ProviderError("GitLab returned project data that is too long. Try again.")
    return {
        "id": project_id,
        "name": name.strip(),
        "full_name": path.strip(),
        "owner": {"login": owner},
        "html_url": web_url,
        "private": data.get("visibility") == "private",
        "default_branch": data.get("default_branch") if isinstance(data.get("default_branch"), str) else None,
        "_owner_path": owner,
    }


def _list_gitlab_projects(token, page):
    base = _gitlab_base_url()
    response = _provider_response(
        f"{base}/api/v4/projects",
        _gitlab_headers(token),
        "GitLab",
        params={
            "membership": "true",
            "simple": "true",
            "per_page": 100,
            "page": page,
            "order_by": "last_activity_at",
        },
    )
    data = _response_json(response, "GitLab")
    if not isinstance(data, list):
        raise ProviderError("GitLab returned an unreadable project list. Try again.")
    projects = []
    for item in data[:100]:
        normalized = _normalize_gitlab_project(item)
        normalized.pop("_owner_path", None)
        projects.append(normalized)
    total_count = len(projects)
    headers = getattr(response, "headers", {})
    raw_total = headers.get("X-Total") if hasattr(headers, "get") else None
    if raw_total is not None:
        try:
            total_count = int(raw_total)
        except (TypeError, ValueError):
            total_count = len(projects)
    return {"repositories": projects, "total_count": total_count}


def _get_gitlab_project(token, project_id):
    base = _gitlab_base_url()
    response = _provider_response(
        f"{base}/api/v4/projects/{project_id}", _gitlab_headers(token), "GitLab"
    )
    return _normalize_gitlab_project(_response_json(response, "GitLab"))


def _safe_gitlab_timestamp(value):
    if not isinstance(value, str) or not GITLAB_TS_RE.fullmatch(value):
        return None
    return value


def _gitlab_web_url(url):
    if not isinstance(url, str) or len(url) > 500:
        raise ProviderError("GitLab returned merge request data with an unexpected format. Try again.")
    base = urlsplit(_gitlab_base_url())
    parts = urlsplit(url)
    if (
        parts.scheme not in ("http", "https")
        or parts.scheme != base.scheme
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
        or parts.netloc.lower() != base.netloc.lower()
    ):
        raise ProviderError("GitLab returned merge request data with an unexpected format. Try again.")
    return url


def _normalize_gitlab_merge_request(data):
    if not isinstance(data, dict):
        raise ProviderError("GitLab returned an unreadable merge request list. Try again.")
    iid = data.get("iid")
    title = _clean_text(data.get("title"), 300)
    if isinstance(iid, bool) or not isinstance(iid, int) or iid <= 0 or not title:
        raise ProviderError("GitLab returned merge request data with an unexpected format. Try again.")
    author_data = data.get("author") if isinstance(data.get("author"), dict) else {}
    author = _clean_text(author_data.get("username"), 100) or "unknown"
    url = _gitlab_web_url(data.get("web_url"))
    raw_state = data.get("state") if isinstance(data.get("state"), str) else ""
    state = {"opened": "open", "merged": "merged", "closed": "closed"}.get(raw_state, "unknown")
    merged_at = _safe_gitlab_timestamp(data.get("merged_at"))
    if merged_at:
        state = "merged"
    source_branch = _clean_text(data.get("source_branch"), 200)
    target_branch = _clean_text(data.get("target_branch"), 200)
    description = _clean_text(data.get("description"), PR_BODY_MATCH_CHARS)
    return {
        "number": iid,
        "title": title,
        "state": state,
        "draft": bool(data.get("draft") or data.get("work_in_progress")),
        "author": author,
        "url": url,
        "source_branch": source_branch,
        "target_branch": target_branch,
        "created_at": _safe_gitlab_timestamp(data.get("created_at")),
        "updated_at": _safe_gitlab_timestamp(data.get("updated_at")),
        "merged_at": merged_at,
        "_match_text": f"{title}\n{description}\n{source_branch}".lower(),
    }


def _list_gitlab_merge_requests(token, project_id, page):
    if isinstance(project_id, bool) or not isinstance(project_id, int) or project_id <= 0:
        raise ProviderError("The linked GitLab project is not valid. Link it again.", status.HTTP_400_BAD_REQUEST)
    base = _gitlab_base_url()
    response = _provider_response(
        f"{base}/api/v4/projects/{project_id}/merge_requests",
        _gitlab_headers(token),
        "GitLab",
        params={
            "state": "all",
            "scope": "all",
            "order_by": "updated_at",
            "sort": "desc",
            "per_page": PR_PAGE_SIZE,
            "page": page,
        },
    )
    data = _response_json(response, "GitLab")
    if not isinstance(data, list):
        raise ProviderError("GitLab returned an unreadable merge request list. Try again.")
    return [_normalize_gitlab_merge_request(item) for item in data[:PR_PAGE_SIZE]]


def _workspace_gitlab_merge_requests(workspace_integration, sync, page):
    """Recent GitLab merge requests for one linked project, cached briefly."""
    cache_key = f"gitlab-mrs:{workspace_integration.id}:{sync.gitlab_project_id}:{page}"
    try:
        cached = cache.get(cache_key)
    except Exception:
        cached = None
    if isinstance(cached, list):
        return [dict(item) for item in cached if isinstance(item, dict)]
    token = _get_token(workspace_integration, "GitLab")
    items = _list_gitlab_merge_requests(token, sync.gitlab_project_id, page)
    try:
        cache.set(cache_key, items, PR_CACHE_SECONDS)
    except Exception:
        pass
    return items


def _integration_defaults(provider):
    if provider == "github":
        return {
            "title": "GitHub",
            "network": 2,
            "description": {"short": "Connect a GitHub account and link repositories to projects."},
            "author": "GMC Jira",
            "metadata": {"token_url": GITHUB_TOKEN_URL},
            "verified": True,
        }
    return {
        "title": "GitLab",
        "network": 2,
        "description": {"short": "Connect a GitLab account and link projects to projects."},
        "author": "GMC Jira",
        "metadata": {"token_url": GITLAB_TOKEN_URL},
        "verified": True,
    }


def _ensure_integration(provider):
    integration, _ = Integration.objects.get_or_create(
        provider=provider, defaults=_integration_defaults(provider)
    )
    return integration


class TokenAppIntegrationListEndpoint(BaseAPIView):
    def get(self, request):
        for provider in PROVIDER_LABELS:
            _ensure_integration(provider)
        integrations = Integration.objects.filter(provider__in=PROVIDER_LABELS).order_by("provider")
        return Response([_serialize_app_integration(item) for item in integrations], status=status.HTTP_200_OK)


class TokenWorkspaceIntegrationListEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        integrations = (
            WorkspaceIntegration.objects.filter(workspace__slug=slug)
            .select_related("integration", "workspace", "actor")
            .order_by("created_at")
        )
        return Response([_serialize_workspace_integration(item) for item in integrations], status=status.HTTP_200_OK)


class TokenWorkspaceIntegrationConnectEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, provider):
        provider = (provider or "").lower()
        if provider not in PROVIDER_LABELS:
            return Response({"error": "Unsupported integration provider."}, status=status.HTTP_404_NOT_FOUND)
        try:
            workspace = Workspace.objects.get(slug=slug)
        except Workspace.DoesNotExist:
            return Response({"error": "Workspace not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data if isinstance(request.data, dict) else {}
        token = data.get("access_token")
        if not isinstance(token, str) or not token.strip():
            return Response(
                {"error": f"Add a {PROVIDER_LABELS[provider]} access token to connect."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        token = token.strip()
        if len(token) > TOKEN_MAX_LENGTH or any(character.isspace() for character in token):
            return Response(
                {"error": "The access token format is not valid."}, status=status.HTTP_400_BAD_REQUEST
            )
        try:
            metadata = (
                _validate_github_token(token) if provider == "github" else _validate_gitlab_token(token)
            )
        except ProviderError as error:
            return Response({"error": error.message}, status=error.status_code)
        template = _ensure_integration(provider)
        encrypted = encrypt_data(token)
        if not encrypted:
            return Response(
                {"error": "The access token could not be stored securely. Try again."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        with transaction.atomic():
            actor, api_token = _integration_bot(workspace)
            workspace_integration, _ = WorkspaceIntegration.objects.update_or_create(
                workspace=workspace,
                integration=template,
                defaults={
                    "actor": actor,
                    "api_token": api_token,
                    "metadata": metadata,
                    "config": {"access_token": encrypted},
                },
            )
        return Response(
            _serialize_workspace_integration(workspace_integration), status=status.HTTP_200_OK
        )


class TokenWorkspaceIntegrationDeleteEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, pk):
        try:
            workspace_integration = WorkspaceIntegration.objects.select_related(
                "integration", "workspace", "actor", "api_token"
            ).get(id=pk, workspace__slug=slug)
        except WorkspaceIntegration.DoesNotExist:
            return Response({"error": "Workspace integration not found."}, status=status.HTTP_404_NOT_FOUND)
        actor = workspace_integration.actor
        api_token = workspace_integration.api_token
        provider = workspace_integration.integration.provider
        with transaction.atomic():
            if provider == "github":
                syncs = GithubRepositorySync.objects.filter(workspace_integration=workspace_integration)
                repository_ids = list(syncs.values_list("repository_id", flat=True))
                syncs.delete()
                GithubRepository.objects.filter(id__in=repository_ids).delete()
            elif provider == "gitlab":
                GitlabProjectSync.objects.filter(workspace_integration=workspace_integration).delete()
            workspace_integration.delete()
            if not WorkspaceIntegration.objects.filter(actor=actor).exists():
                APIToken.objects.filter(pk=api_token.pk).delete()
                if actor.is_bot:
                    User.objects.filter(pk=actor.pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class GithubRepositoriesEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, integration_id):
        workspace_integration = _get_workspace_integration(slug, integration_id, "github")
        if workspace_integration is None:
            return Response(
                {"error": "GitHub integration is not connected for this workspace."},
                status=status.HTTP_404_NOT_FOUND,
            )
        page, error = _parse_page(request.query_params.get("page"))
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        try:
            token = _get_token(workspace_integration, "GitHub")
            data = _list_github_repositories(token, page)
        except ProviderError as error:
            return Response({"error": error.message}, status=error.status_code)
        return Response(data, status=status.HTTP_200_OK)


class GitlabRepositoriesEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, integration_id):
        workspace_integration = _get_workspace_integration(slug, integration_id, "gitlab")
        if workspace_integration is None:
            return Response(
                {"error": "GitLab integration is not connected for this workspace."},
                status=status.HTTP_404_NOT_FOUND,
            )
        page, error = _parse_page(request.query_params.get("page"))
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        try:
            token = _get_token(workspace_integration, "GitLab")
            data = _list_gitlab_projects(token, page)
        except ProviderError as error:
            return Response({"error": error.message}, status=error.status_code)
        return Response(data, status=status.HTTP_200_OK)


class GithubRepositorySyncEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, project_id, integration_id):
        project = _get_project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_use_project(request, slug, project_id):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        workspace_integration = _get_workspace_integration(slug, integration_id, "github")
        if workspace_integration is None:
            return Response(
                {"error": "GitHub integration is not connected for this workspace."},
                status=status.HTTP_404_NOT_FOUND,
            )
        syncs = (
            GithubRepositorySync.objects.filter(project=project, workspace_integration=workspace_integration)
            .select_related("repository")
            .order_by("created_at")
        )
        return Response([_serialize_github_sync(item) for item in syncs], status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, project_id, integration_id):
        project = _get_project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_use_project(request, slug, project_id):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        workspace_integration = _get_workspace_integration(slug, integration_id, "github")
        if workspace_integration is None:
            return Response(
                {"error": "GitHub integration is not connected for this workspace."},
                status=status.HTTP_404_NOT_FOUND,
            )
        data = request.data if isinstance(request.data, dict) else {}
        owner = data.get("owner")
        name = data.get("name")
        requested_id = data.get("repository_id")
        if requested_id is not None and (
            isinstance(requested_id, bool) or not isinstance(requested_id, int) or requested_id <= 0
        ):
            return Response({"error": "Choose a valid GitHub repository."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            token = _get_token(workspace_integration, "GitHub")
            repository = _get_github_repository(token, owner, name)
        except ProviderError as error:
            return Response({"error": error.message}, status=error.status_code)
        if requested_id is not None and repository["id"] != requested_id:
            return Response(
                {"error": "Repository details changed. Refresh the list and try again."},
                status=status.HTTP_409_CONFLICT,
            )
        duplicate = (
            GithubRepositorySync.objects.filter(
                project__workspace=project.workspace,
                repository__repository_id=repository["id"],
            )
            .exclude(project=project)
            .exists()
        )
        if duplicate:
            return Response(
                {"error": "This GitHub repository is already linked to another project."},
                status=status.HTTP_409_CONFLICT,
            )
        try:
            with transaction.atomic():
                existing = GithubRepositorySync.objects.filter(
                    project=project, workspace_integration=workspace_integration
                )
                old_repository_ids = list(existing.values_list("repository_id", flat=True))
                existing.delete()
                GithubRepository.objects.filter(id__in=old_repository_ids).delete()
                github_repo = GithubRepository.objects.create(
                    project=project,
                    name=repository["name"],
                    owner=repository["owner"]["login"],
                    repository_id=repository["id"],
                    url=repository["html_url"],
                )
                sync = GithubRepositorySync.objects.create(
                    project=project,
                    repository=github_repo,
                    actor=workspace_integration.actor,
                    workspace_integration=workspace_integration,
                    credentials={},
                )
        except IntegrityError:
            return Response(
                {"error": "This repository is already linked. Refresh the page and try again."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(_serialize_github_sync(sync), status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def delete(self, request, slug, project_id, integration_id, sync_id=None):
        if sync_id is None:
            return Response({"error": "A repository link ID is required."}, status=status.HTTP_400_BAD_REQUEST)
        project = _get_project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_use_project(request, slug, project_id):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        workspace_integration = _get_workspace_integration(slug, integration_id, "github")
        if workspace_integration is None:
            return Response(
                {"error": "GitHub integration is not connected for this workspace."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            sync = GithubRepositorySync.objects.select_related("repository").get(
                id=sync_id, project=project, workspace_integration=workspace_integration
            )
        except GithubRepositorySync.DoesNotExist:
            return Response({"error": "Repository link not found."}, status=status.HTTP_404_NOT_FOUND)
        repository = sync.repository
        with transaction.atomic():
            sync.delete()
            GithubRepository.objects.filter(pk=repository.pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class GitlabProjectSyncEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, project_id, integration_id):
        project = _get_project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_use_project(request, slug, project_id):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        workspace_integration = _get_workspace_integration(slug, integration_id, "gitlab")
        if workspace_integration is None:
            return Response(
                {"error": "GitLab integration is not connected for this workspace."},
                status=status.HTTP_404_NOT_FOUND,
            )
        syncs = GitlabProjectSync.objects.filter(
            project=project, workspace_integration=workspace_integration
        ).order_by("created_at")
        return Response([_serialize_gitlab_sync(item) for item in syncs], status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, project_id, integration_id):
        project = _get_project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_use_project(request, slug, project_id):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        workspace_integration = _get_workspace_integration(slug, integration_id, "gitlab")
        if workspace_integration is None:
            return Response(
                {"error": "GitLab integration is not connected for this workspace."},
                status=status.HTTP_404_NOT_FOUND,
            )
        data = request.data if isinstance(request.data, dict) else {}
        requested_id = data.get("repository_id")
        if isinstance(requested_id, bool):
            requested_id = None
        else:
            try:
                requested_id = int(requested_id)
            except (TypeError, ValueError):
                requested_id = None
        if requested_id is None or requested_id <= 0:
            return Response({"error": "Choose a valid GitLab project."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            token = _get_token(workspace_integration, "GitLab")
            gitlab_project = _get_gitlab_project(token, requested_id)
        except ProviderError as error:
            return Response({"error": error.message}, status=error.status_code)
        duplicate = (
            GitlabProjectSync.objects.filter(
                workspace=project.workspace, gitlab_project_id=gitlab_project["id"]
            )
            .exclude(project=project, workspace_integration=workspace_integration)
            .exists()
        )
        if duplicate:
            return Response(
                {"error": "This GitLab project is already linked to another project."},
                status=status.HTTP_409_CONFLICT,
            )
        try:
            with transaction.atomic():
                GitlabProjectSync.objects.filter(
                    project=project, workspace_integration=workspace_integration
                ).delete()
                sync = GitlabProjectSync.objects.create(
                    project=project,
                    gitlab_project_id=gitlab_project["id"],
                    name=gitlab_project["name"],
                    path_with_namespace=gitlab_project["full_name"],
                    owner=gitlab_project["_owner_path"],
                    url=gitlab_project["html_url"],
                    actor=workspace_integration.actor,
                    workspace_integration=workspace_integration,
                    credentials={},
                )
        except IntegrityError:
            return Response(
                {"error": "This GitLab project is already linked. Refresh the page and try again."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(_serialize_gitlab_sync(sync), status=status.HTTP_201_CREATED)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def delete(self, request, slug, project_id, integration_id, sync_id=None):
        if sync_id is None:
            return Response({"error": "A project link ID is required."}, status=status.HTTP_400_BAD_REQUEST)
        project = _get_project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_use_project(request, slug, project_id):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        workspace_integration = _get_workspace_integration(slug, integration_id, "gitlab")
        if workspace_integration is None:
            return Response(
                {"error": "GitLab integration is not connected for this workspace."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            sync = GitlabProjectSync.objects.get(
                id=sync_id, project=project, workspace_integration=workspace_integration
            )
        except GitlabProjectSync.DoesNotExist:
            return Response({"error": "Project link not found."}, status=status.HTTP_404_NOT_FOUND)
        sync.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class GithubProjectPullRequestsEndpoint(BaseAPIView):
    """Recent GitHub pull requests for the repository linked to a project."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, project_id):
        project = _get_project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_use_project(request, slug, project_id):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        sync = _project_repository_sync(project)
        if sync is None:
            return Response(
                {"error": "Link a GitHub repository to this project first."},
                status=status.HTTP_404_NOT_FOUND,
            )
        page, error = _parse_page(request.query_params.get("page"))
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        try:
            pull_requests = _workspace_github_pull_requests(
                sync.workspace_integration, sync.repository, page
            )
        except ProviderError as provider_error:
            return Response({"error": provider_error.message}, status=provider_error.status_code)
        payload = _pull_request_payload(project, slug, pull_requests)
        return Response(
            {
                "repository": _repository_summary(sync.repository),
                "pull_requests": payload,
                "has_more": len(pull_requests) == PR_PAGE_SIZE,
            },
            status=status.HTTP_200_OK,
        )


class GithubIssuePullRequestsEndpoint(BaseAPIView):
    """GitHub pull requests whose title, body or branch names one work item."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, project_id, issue_id):
        project = _get_project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_use_project(request, slug, project_id):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        issue = Issue.issue_objects.filter(
            id=issue_id, project=project, workspace__slug=slug
        ).only("id", "name", "sequence_id", "project_id").first()
        if issue is None:
            return Response({"error": "Work item not found."}, status=status.HTTP_404_NOT_FOUND)
        sync = _project_repository_sync(project)
        if sync is None:
            return Response(
                {"error": "Link a GitHub repository to this project first."},
                status=status.HTTP_404_NOT_FOUND,
            )
        page, error = _parse_page(request.query_params.get("page"))
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        try:
            pull_requests = _workspace_github_pull_requests(
                sync.workspace_integration, sync.repository, page
            )
        except ProviderError as provider_error:
            return Response({"error": provider_error.message}, status=provider_error.status_code)
        matching = _issue_matching_pull_requests(project, issue, pull_requests)
        payload = _pull_request_payload(project, slug, matching)
        return Response(
            {
                "repository": _repository_summary(sync.repository),
                "pull_requests": payload,
                "has_more": len(pull_requests) == PR_PAGE_SIZE,
            },
            status=status.HTTP_200_OK,
        )


class GitlabProjectMergeRequestsEndpoint(BaseAPIView):
    """Recent GitLab merge requests for the project linked to a project."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, project_id):
        project = _get_project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_use_project(request, slug, project_id):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        sync = _project_gitlab_sync(project)
        if sync is None:
            return Response(
                {"error": "Link a GitLab project to this project first."},
                status=status.HTTP_404_NOT_FOUND,
            )
        page, error = _parse_page(request.query_params.get("page"))
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        try:
            merge_requests = _workspace_gitlab_merge_requests(sync.workspace_integration, sync, page)
        except ProviderError as provider_error:
            return Response({"error": provider_error.message}, status=provider_error.status_code)
        payload = _pull_request_payload(project, slug, merge_requests)
        return Response(
            {
                "repository": _gitlab_repository_summary(sync),
                "pull_requests": payload,
                "has_more": len(merge_requests) == PR_PAGE_SIZE,
            },
            status=status.HTTP_200_OK,
        )


class GitlabIssueMergeRequestsEndpoint(BaseAPIView):
    """GitLab merge requests whose title, description or branches name one work item."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, project_id, issue_id):
        project = _get_project(slug, project_id)
        if project is None:
            return Response({"error": "Project not found."}, status=status.HTTP_404_NOT_FOUND)
        if not _can_use_project(request, slug, project_id):
            return Response({"error": "You don't have the required permissions."}, status=status.HTTP_403_FORBIDDEN)
        issue = Issue.issue_objects.filter(
            id=issue_id, project=project, workspace__slug=slug
        ).only("id", "name", "sequence_id", "project_id").first()
        if issue is None:
            return Response({"error": "Work item not found."}, status=status.HTTP_404_NOT_FOUND)
        sync = _project_gitlab_sync(project)
        if sync is None:
            return Response(
                {"error": "Link a GitLab project to this project first."},
                status=status.HTTP_404_NOT_FOUND,
            )
        page, error = _parse_page(request.query_params.get("page"))
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        try:
            merge_requests = _workspace_gitlab_merge_requests(sync.workspace_integration, sync, page)
        except ProviderError as provider_error:
            return Response({"error": provider_error.message}, status=provider_error.status_code)
        matching = _issue_matching_pull_requests(project, issue, merge_requests)
        payload = _pull_request_payload(project, slug, matching)
        return Response(
            {
                "repository": _gitlab_repository_summary(sync),
                "pull_requests": payload,
                "has_more": len(merge_requests) == PR_PAGE_SIZE,
            },
            status=status.HTTP_200_OK,
        )


def _integration_bot(workspace):
    username = f"integration_bot_{workspace.id}"
    bot, created = User.objects.get_or_create(
        username=username,
        defaults={
            "email": f"{username}@localhost",
            "first_name": "GMC Jira",
            "last_name": "Integration",
            "is_bot": True,
            "is_active": True,
            "is_password_autoset": True,
        },
    )
    if created:
        bot.set_unusable_password()
        bot.save(update_fields=["password"])
    api_token, _ = APIToken.objects.get_or_create(
        label=f"integration-{workspace.slug}",
        workspace=workspace,
        user=bot,
        defaults={
            "description": "Internal token for workspace integration links",
            "user_type": 1,
        },
    )
    return bot, api_token


def _get_workspace_integration(slug, integration_id, provider):
    try:
        return WorkspaceIntegration.objects.select_related("workspace", "integration", "actor").get(
            id=integration_id,
            workspace__slug=slug,
            integration__provider=provider,
        )
    except WorkspaceIntegration.DoesNotExist:
        return None


def _get_project(slug, project_id):
    try:
        return Project.objects.get(pk=project_id, workspace__slug=slug)
    except Project.DoesNotExist:
        return None


def _can_use_project(request, slug, project_id):
    """Workspace admins can manage any workspace project. Other workspace
    members need an active membership of the project. Guests are blocked by
    the route decorator before this check."""
    if WorkspaceMember.objects.filter(
        member=request.user,
        workspace__slug=slug,
        role=ROLE.ADMIN.value,
        is_active=True,
    ).exists():
        return True
    return ProjectMember.objects.filter(
        member=request.user,
        project_id=project_id,
        workspace__slug=slug,
        is_active=True,
    ).exists()


def _project_repository_sync(project):
    return (
        GithubRepositorySync.objects.filter(project=project)
        .select_related("repository", "workspace_integration", "workspace_integration__integration")
        .order_by("created_at")
        .first()
    )


def _project_gitlab_sync(project):
    return (
        GitlabProjectSync.objects.filter(project=project)
        .select_related("workspace_integration", "workspace_integration__integration")
        .order_by("created_at")
        .first()
    )


def _issue_matching_pull_requests(project, issue, pull_requests):
    identifier = (project.identifier or "").strip()
    if not identifier:
        return []
    pattern = re.compile(
        r"(?<![a-z0-9])" + re.escape(identifier.lower()) + rf"-{issue.sequence_id}(?![0-9])"
    )
    return [item for item in pull_requests if pattern.search(item.get("_match_text", ""))]


def _pull_request_payload(project, workspace_slug, pull_requests):
    """Attach work items whose short code appears in a pull request title,
    body, or source branch. Only work items in the same project can match."""
    identifier = (project.identifier or "").strip()
    issues_by_sequence = {}
    pattern = None
    if identifier:
        issues_by_sequence = {
            issue.sequence_id: issue
            for issue in Issue.issue_objects.filter(project=project).only(
                "id", "name", "sequence_id", "project_id"
            )
        }
        pattern = re.compile(
            r"(?<![a-z0-9])" + re.escape(identifier.lower()) + r"-(\d{1,9})(?![0-9])"
        )
    payload = []
    for item in pull_requests:
        linked = []
        if pattern is not None:
            seen = set()
            for match in pattern.finditer(item.get("_match_text", "")):
                issue = issues_by_sequence.get(int(match.group(1)))
                if issue is None or issue.id in seen:
                    continue
                seen.add(issue.id)
                linked.append(
                    {
                        "id": str(issue.id),
                        "identifier": f"{identifier}-{issue.sequence_id}",
                        "title": _clean_text(issue.name, 255),
                        "url": f"/{workspace_slug}/projects/{issue.project_id}/issues/{issue.id}",
                    }
                )
                if len(linked) >= MAX_LINKED_PRS_PER_ITEM:
                    break
        public_item = {key: value for key, value in item.items() if not key.startswith("_")}
        public_item["linked_work_items"] = linked
        payload.append(public_item)
    return payload


def _repository_summary(repository):
    return {
        "id": repository.repository_id,
        "owner": repository.owner,
        "name": repository.name,
        "full_name": f"{repository.owner}/{repository.name}",
        "url": repository.url,
    }


def _gitlab_repository_summary(sync):
    return {
        "id": sync.gitlab_project_id,
        "owner": sync.owner,
        "name": sync.name,
        "full_name": sync.path_with_namespace,
        "url": sync.url,
    }


def _get_token(workspace_integration, provider_label):
    config = workspace_integration.config if isinstance(workspace_integration.config, dict) else {}
    encrypted = config.get("access_token")
    token = decrypt_data(encrypted) if isinstance(encrypted, str) else ""
    if not token:
        raise ProviderError(
            f"The saved {provider_label} token cannot be read. Reconnect the integration.",
            status.HTTP_400_BAD_REQUEST,
        )
    return token


def _parse_page(raw):
    if raw is None or raw == "":
        return 1, None
    try:
        page = int(raw)
    except (TypeError, ValueError):
        return None, "Page must be a number."
    if page < 1 or page > PAGE_MAX:
        return None, "Page number is not valid."
    return page, None


def _serialize_app_integration(integration):
    return {
        "id": str(integration.id),
        "provider": integration.provider,
        "title": integration.title,
        "network": integration.network,
        "description": integration.description,
        "author": integration.author,
        "webhook_url": integration.webhook_url,
        "webhook_secret": "",
        "redirect_url": integration.redirect_url,
        "metadata": integration.metadata or {},
        "verified": integration.verified,
        "avatar_url": integration.avatar_url,
        "created_at": integration.created_at.isoformat() if integration.created_at else None,
        "updated_at": integration.updated_at.isoformat() if integration.updated_at else None,
        "created_by": str(integration.created_by_id) if integration.created_by_id else None,
        "updated_by": str(integration.updated_by_id) if integration.updated_by_id else None,
    }


def _serialize_workspace_integration(workspace_integration):
    return {
        "id": str(workspace_integration.id),
        "workspace": str(workspace_integration.workspace_id),
        "actor": str(workspace_integration.actor_id),
        "api_token": "",
        "config": {},
        "metadata": workspace_integration.metadata or {},
        "integration": str(workspace_integration.integration_id),
        "integration_detail": _serialize_app_integration(workspace_integration.integration),
        "created_at": workspace_integration.created_at.isoformat() if workspace_integration.created_at else None,
        "updated_at": workspace_integration.updated_at.isoformat() if workspace_integration.updated_at else None,
        "created_by": str(workspace_integration.created_by_id) if workspace_integration.created_by_id else None,
        "updated_by": str(workspace_integration.updated_by_id) if workspace_integration.updated_by_id else None,
    }


def _serialize_github_sync(sync):
    repository = sync.repository
    return {
        "id": str(sync.id),
        "project": str(sync.project_id),
        "workspace_integration": str(sync.workspace_integration_id),
        "repo_detail": {
            "repository_id": repository.repository_id,
            "owner": repository.owner,
            "name": repository.name,
            "full_name": f"{repository.owner}/{repository.name}",
            "url": repository.url,
        },
    }


def _serialize_gitlab_sync(sync):
    return {
        "id": str(sync.id),
        "project": str(sync.project_id),
        "workspace_integration": str(sync.workspace_integration_id),
        "repo_detail": {
            "repository_id": sync.gitlab_project_id,
            "owner": sync.owner,
            "name": sync.name,
            "full_name": sync.path_with_namespace,
            "url": sync.url,
        },
    }
