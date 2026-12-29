import pytest
from plane.db.models import (
    APIToken,
    GithubRepository,
    GithubRepositorySync,
    GitlabProjectSync,
    Issue,
    Project,
    ProjectMember,
    User,
    WorkspaceIntegration,
    WorkspaceMember,
)
from plane.license.utils.encryption import decrypt_data, encrypt_data


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(
        workspace=workspace,
        name="Integration Project",
        identifier="INTG",
        created_by=create_user,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def second_project(workspace, create_user):
    project = Project.objects.create(
        workspace=workspace,
        name="Second Project",
        identifier="INT2",
        created_by=create_user,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def member_user(db, workspace):
    user = User.objects.create(
        email="integration-member@plane.test",
        username="integration-member",
        first_name="Member",
        last_name="User",
    )
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


@pytest.fixture
def outsider(db):
    return User.objects.create(
        email="integration-outsider@plane.test",
        username="integration-outsider",
        first_name="Outside",
        last_name="User",
    )


def _github_metadata(login="octo"):
    return {"provider": "github", "account_login": login, "account_name": "Octo Cat"}


def _gitlab_metadata(username="gitlab-user"):
    return {"provider": "gitlab", "account_login": username, "account_name": "GitLab User"}


def _connect_github(api_client, monkeypatch, login="octo", token="github-secret-token"):
    monkeypatch.setattr(
        "plane.app.views.integration._validate_github_token", lambda value: _github_metadata(login)
    )
    return api_client.post(
        "/api/workspaces/test-workspace/token-integrations/github/",
        {"access_token": token},
        format="json",
    )


def _connect_gitlab(api_client, monkeypatch, username="gitlab-user", token="gitlab-secret-token"):
    monkeypatch.setattr(
        "plane.app.views.integration._validate_gitlab_token", lambda value: _gitlab_metadata(username)
    )
    return api_client.post(
        "/api/workspaces/test-workspace/token-integrations/gitlab/",
        {"access_token": token},
        format="json",
    )


def _github_repo(repo_id=101, owner="octo", name="repo"):
    return {
        "id": repo_id,
        "name": name,
        "full_name": f"{owner}/{name}",
        "owner": {"login": owner},
        "html_url": f"https://github.com/{owner}/{name}",
        "private": False,
        "default_branch": "main",
    }


def _gitlab_project(project_id=202, owner="group", name="project"):
    return {
        "id": project_id,
        "name": name,
        "full_name": f"{owner}/{name}",
        "owner": {"login": owner},
        "html_url": f"https://gitlab.com/{owner}/{name}",
        "private": True,
        "default_branch": "main",
        "_owner_path": owner,
    }


@pytest.mark.django_db
def test_integration_catalog_lists_github_and_gitlab(api_client, create_user):
    assert api_client.get("/api/integrations/token/").status_code == 401
    api_client.force_authenticate(user=create_user)
    response = api_client.get("/api/integrations/token/")
    assert response.status_code == 200
    providers = [item["provider"] for item in response.data]
    assert providers == ["github", "gitlab"]
    assert all(item["webhook_secret"] == "" for item in response.data)


@pytest.mark.django_db
def test_connect_github_encrypts_token_and_never_returns_it(api_client, workspace, create_user, monkeypatch):
    api_client.force_authenticate(user=create_user)
    token = "github-secret-token-value"
    response = _connect_github(api_client, monkeypatch, token=token)
    assert response.status_code == 200
    assert token not in str(response.data)
    assert response.data["config"] == {}
    assert response.data["metadata"]["account_login"] == "octo"
    assert response.data["integration_detail"]["provider"] == "github"

    workspace_integration = WorkspaceIntegration.objects.get(integration__provider="github")
    assert workspace_integration.config["access_token"] != token
    assert decrypt_data(workspace_integration.config["access_token"]) == token
    assert workspace_integration.metadata["account_name"] == "Octo Cat"

    list_response = api_client.get("/api/workspaces/test-workspace/token-integrations/")
    assert list_response.status_code == 200
    assert len(list_response.data) == 1
    assert token not in str(list_response.data)
    assert list_response.data[0]["config"] == {}


@pytest.mark.django_db
def test_connect_github_twice_reuses_integration_and_bot(api_client, workspace, create_user, monkeypatch):
    api_client.force_authenticate(user=create_user)

    first = _connect_github(api_client, monkeypatch, login="octo", token="first-secret-token")
    assert first.status_code == 200
    integration_id = first.data["id"]
    workspace_integration = WorkspaceIntegration.objects.get(integration__provider="github")
    actor_id = workspace_integration.actor_id
    api_token_id = workspace_integration.api_token_id

    monkeypatch.setattr(
        "plane.app.views.integration._validate_github_token",
        lambda value: _github_metadata("octo-renamed"),
    )
    second = api_client.post(
        "/api/workspaces/test-workspace/token-integrations/github/",
        {"access_token": "second-secret-token"},
        format="json",
    )
    assert second.status_code == 200
    assert second.data["id"] == integration_id
    assert second.data["metadata"]["account_login"] == "octo-renamed"
    assert "second-secret-token" not in str(second.data)
    assert WorkspaceIntegration.objects.filter(integration__provider="github").count() == 1
    workspace_integration.refresh_from_db()
    assert workspace_integration.actor_id == actor_id
    assert workspace_integration.api_token_id == api_token_id
    assert decrypt_data(workspace_integration.config["access_token"]) == "second-secret-token"
    assert User.objects.filter(username=f"integration_bot_{workspace.id}", is_bot=True).count() == 1
    assert APIToken.objects.filter(user_id=actor_id).count() == 1


@pytest.mark.django_db
def test_connect_requires_workspace_admin_and_valid_token(api_client, create_user, member_user, monkeypatch):
    api_client.force_authenticate(user=member_user)
    assert _connect_github(api_client, monkeypatch).status_code == 403

    api_client.force_authenticate(user=create_user)
    assert (
        api_client.post(
            "/api/workspaces/test-workspace/token-integrations/github/",
            {},
            format="json",
        ).status_code
        == 400
    )
    response = api_client.post(
        "/api/workspaces/test-workspace/token-integrations/github/",
        {"access_token": "bad token with spaces"},
        format="json",
    )
    assert response.status_code == 400
    assert "format" in response.data["error"].lower()
    assert (
        api_client.post(
            "/api/workspaces/test-workspace/token-integrations/bitbucket/",
            {"access_token": "some-token"},
            format="json",
        ).status_code
        == 404
    )


@pytest.mark.django_db
def test_github_repository_listing_checks_access_and_page(api_client, create_user, member_user, monkeypatch):
    api_client.force_authenticate(user=create_user)
    response = _connect_github(api_client, monkeypatch)
    integration_id = response.data["id"]

    monkeypatch.setattr(
        "plane.app.views.integration._list_github_repositories",
        lambda token, page: {"repositories": [_github_repo()], "total_count": 1},
    )
    api_client.force_authenticate(user=member_user)
    response = api_client.get(
        f"/api/workspaces/test-workspace/workspace-integrations/{integration_id}/github-repositories/"
    )
    assert response.status_code == 200
    assert response.data["repositories"][0]["full_name"] == "octo/repo"
    assert response.data["total_count"] == 1

    bad_page = api_client.get(
        f"/api/workspaces/test-workspace/workspace-integrations/{integration_id}/github-repositories/?page=0"
    )
    assert bad_page.status_code == 400

    api_client.force_authenticate(user=create_user)
    missing = api_client.get(
        "/api/workspaces/test-workspace/workspace-integrations/00000000-0000-0000-0000-000000000000/github-repositories/"
    )
    assert missing.status_code == 404


@pytest.mark.django_db
def test_github_project_link_list_conflict_and_delete(
    api_client, create_user, project, second_project, member_user, outsider, monkeypatch
):
    api_client.force_authenticate(user=create_user)
    integration_id = _connect_github(api_client, monkeypatch).data["id"]
    monkeypatch.setattr(
        "plane.app.views.integration._get_github_repository",
        lambda token, owner, name: _github_repo(owner=owner, name=name),
    )
    url = (
        f"/api/workspaces/test-workspace/projects/{project.id}/workspace-integrations/"
        f"{integration_id}/github-repository-sync/"
    )

    api_client.force_authenticate(user=member_user)
    assert api_client.get(url).status_code == 403

    api_client.force_authenticate(user=outsider)
    assert api_client.get(url).status_code == 403

    api_client.force_authenticate(user=create_user)
    response = api_client.post(
        url, {"owner": "octo", "name": "repo", "repository_id": 101, "url": "https://github.com/octo/repo"}, format="json"
    )
    assert response.status_code == 201
    assert response.data["repo_detail"]["full_name"] == "octo/repo"
    assert GithubRepository.objects.filter(repository_id=101, project=project).count() == 1
    assert GithubRepositorySync.objects.filter(project=project).count() == 1

    listed = api_client.get(url)
    assert listed.status_code == 200
    assert listed.data[0]["repo_detail"]["owner"] == "octo"

    other_url = (
        f"/api/workspaces/test-workspace/projects/{second_project.id}/workspace-integrations/"
        f"{integration_id}/github-repository-sync/"
    )
    conflict = api_client.post(
        other_url, {"owner": "octo", "name": "repo", "repository_id": 101, "url": "https://github.com/octo/repo"}, format="json"
    )
    assert conflict.status_code == 409

    sync_id = response.data["id"]
    deleted = api_client.delete(f"{url}{sync_id}/")
    assert deleted.status_code == 204
    assert GithubRepositorySync.objects.filter(project=project).count() == 0
    assert GithubRepository.objects.filter(repository_id=101).count() == 0


@pytest.mark.django_db
def test_gitlab_connect_repository_list_and_project_link(
    api_client, create_user, project, second_project, monkeypatch
):
    api_client.force_authenticate(user=create_user)
    response = _connect_gitlab(api_client, monkeypatch)
    assert response.status_code == 200
    integration_id = response.data["id"]
    assert response.data["integration_detail"]["provider"] == "gitlab"
    workspace_integration = WorkspaceIntegration.objects.get(integration__provider="gitlab")
    assert decrypt_data(workspace_integration.config["access_token"]) == "gitlab-secret-token"

    monkeypatch.setattr(
        "plane.app.views.integration._list_gitlab_projects",
        lambda token, page: {"repositories": [_gitlab_project()], "total_count": 1},
    )
    repositories = api_client.get(
        f"/api/workspaces/test-workspace/workspace-integrations/{integration_id}/gitlab-repositories/"
    )
    assert repositories.status_code == 200
    assert repositories.data["repositories"][0]["full_name"] == "group/project"

    monkeypatch.setattr(
        "plane.app.views.integration._get_gitlab_project",
        lambda token, project_id: _gitlab_project(project_id=project_id),
    )
    sync_url = (
        f"/api/workspaces/test-workspace/projects/{project.id}/workspace-integrations/"
        f"{integration_id}/gitlab-project-sync/"
    )
    created = api_client.post(sync_url, {"repository_id": 202}, format="json")
    assert created.status_code == 201
    assert created.data["repo_detail"]["full_name"] == "group/project"
    assert GitlabProjectSync.objects.filter(project=project, gitlab_project_id=202).count() == 1

    second_url = (
        f"/api/workspaces/test-workspace/projects/{second_project.id}/workspace-integrations/"
        f"{integration_id}/gitlab-project-sync/"
    )
    duplicate = api_client.post(second_url, {"repository_id": 202}, format="json")
    assert duplicate.status_code == 409

    listed = api_client.get(sync_url)
    assert listed.status_code == 200
    assert listed.data[0]["repo_detail"]["full_name"] == "group/project"

    deleted = api_client.delete(f"{sync_url}{created.data['id']}/")
    assert deleted.status_code == 204
    assert GitlabProjectSync.objects.filter(project=project).count() == 0

    for bad_id in (True, 0, -1, "abc", None):
        assert api_client.post(sync_url, {"repository_id": bad_id}, format="json").status_code == 400


@pytest.mark.django_db
def test_disconnect_removes_workspace_links(api_client, create_user, project, monkeypatch):
    api_client.force_authenticate(user=create_user)
    integration_id = _connect_github(api_client, monkeypatch).data["id"]
    monkeypatch.setattr(
        "plane.app.views.integration._get_github_repository",
        lambda token, owner, name: _github_repo(owner=owner, name=name),
    )
    url = (
        f"/api/workspaces/test-workspace/projects/{project.id}/workspace-integrations/"
        f"{integration_id}/github-repository-sync/"
    )
    assert api_client.post(url, {"owner": "octo", "name": "repo", "repository_id": 101}, format="json").status_code == 201
    assert WorkspaceIntegration.objects.filter(integration__provider="github").exists()

    deleted = api_client.delete(
        f"/api/workspaces/test-workspace/workspace-integrations/{integration_id}/provider/"
    )
    assert deleted.status_code == 204
    assert not WorkspaceIntegration.objects.filter(integration__provider="github").exists()
    assert not GithubRepositorySync.objects.filter(project=project).exists()
    assert not GithubRepository.objects.filter(repository_id=101).exists()


@pytest.mark.django_db
def test_saved_unreadable_token_asks_user_to_reconnect(api_client, workspace, create_user, monkeypatch):
    api_client.force_authenticate(user=create_user)
    response = _connect_github(api_client, monkeypatch)
    integration_id = response.data["id"]
    workspace_integration = WorkspaceIntegration.objects.get(id=integration_id)
    workspace_integration.config = {"access_token": "not-a-valid-encrypted-value"}
    workspace_integration.save()
    result = api_client.get(
        f"/api/workspaces/test-workspace/workspace-integrations/{integration_id}/github-repositories/"
    )
    assert result.status_code == 400
    assert "Reconnect" in result.data["error"]


def test_provider_http_errors_are_classified_without_leaking_token(monkeypatch):
    from plane.app.views import integration as integration_view

    class FakeResponse:
        def __init__(self, status_code):
            self.status_code = status_code

    for status_code, expected in [(401, 400), (403, 400), (404, 404), (429, 429), (500, 502)]:
        monkeypatch.setattr(
            integration_view.requests, "get", lambda *args, _code=status_code, **kwargs: FakeResponse(_code)
        )
        with pytest.raises(integration_view.ProviderError) as error:
            integration_view._provider_response(
                "https://api.github.com/user", {"Authorization": "Bearer secret-token"}, "GitHub"
            )
        assert error.value.status_code == expected
        assert "secret-token" not in error.value.message


def test_provider_token_validation_uses_provider_headers_and_safe_fields(monkeypatch):
    from plane.app.views import integration as integration_view

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"login": "octo", "name": "Octo Cat"}

    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(integration_view.requests, "get", fake_get)
    metadata = integration_view._validate_github_token("secret-token")
    assert captured["url"] == "https://api.github.com/user"
    assert captured["headers"]["Authorization"] == "Bearer secret-token"
    assert captured["timeout"] == (10, 30)
    assert metadata == {"provider": "github", "account_login": "octo", "account_name": "Octo Cat"}


def test_gitlab_token_validation_respects_configured_host(monkeypatch):
    from plane.app.views import integration as integration_view

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"username": "gitlab-user", "name": "GitLab User"}

    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(
        integration_view,
        "get_configuration_value",
        lambda items: ["https://gitlab.example.com/"],
    )
    monkeypatch.setattr(integration_view.requests, "get", fake_get)
    metadata = integration_view._validate_gitlab_token("gitlab-token")
    assert captured["url"] == "https://gitlab.example.com/api/v4/user"
    assert captured["headers"]["PRIVATE-TOKEN"] == "gitlab-token"
    assert metadata["host"] == "https://gitlab.example.com"
    assert metadata["account_login"] == "gitlab-user"


def _pull_request(number=7, title="Fix login", match="", state="open"):
    return {
        "number": number,
        "title": title,
        "state": state,
        "draft": False,
        "author": "octo",
        "url": f"https://github.com/octo/repo/pull/{number}",
        "source_branch": "intg-1-fix",
        "target_branch": "main",
        "created_at": "2026-12-20T10:00:00Z",
        "updated_at": "2026-12-20T11:00:00Z",
        "merged_at": None,
        "_match_text": match,
    }


def _create_issue(project, workspace, create_user, name="Fix login"):
    issue = Issue(name=name, project=project, workspace=workspace, description_html="")
    issue.save(created_by_id=create_user.id)
    return issue


@pytest.mark.django_db
def test_github_pull_requests_link_work_items_and_hide_private_fields(
    api_client, workspace, create_user, project, member_user, outsider, monkeypatch
):
    api_client.force_authenticate(user=create_user)
    integration_id = _connect_github(api_client, monkeypatch).data["id"]
    monkeypatch.setattr(
        "plane.app.views.integration._get_github_repository",
        lambda token, owner, name: _github_repo(owner=owner, name=name),
    )
    sync_url = (
        f"/api/workspaces/test-workspace/projects/{project.id}/workspace-integrations/"
        f"{integration_id}/github-repository-sync/"
    )
    assert (
        api_client.post(
            sync_url, {"owner": "octo", "name": "repo", "repository_id": 101}, format="json"
        ).status_code
        == 201
    )
    issue = _create_issue(project, workspace, create_user)
    other_issue = _create_issue(project, workspace, create_user, name="Other work")
    pr_url = f"/api/workspaces/test-workspace/projects/{project.id}/github-pull-requests/"
    issue_pr_url = (
        f"/api/workspaces/test-workspace/projects/{project.id}/issues/"
        f"{issue.id}/github-pull-requests/"
    )

    prs = [
        _pull_request(
            number=7,
            match=f"intg-{issue.sequence_id} fix login intg-{other_issue.sequence_id} secret body",
        ),
        _pull_request(number=8, title="Unrelated change", match="nothing linked"),
    ]
    monkeypatch.setattr(
        "plane.app.views.integration._workspace_github_pull_requests",
        lambda integration, repository, page: [dict(item) for item in prs],
    )

    response = api_client.get(pr_url)
    assert response.status_code == 200
    assert response.data["repository"]["full_name"] == "octo/repo"
    assert len(response.data["pull_requests"]) == 2
    linked_codes = [
        item["identifier"] for item in response.data["pull_requests"][0]["linked_work_items"]
    ]
    assert linked_codes == [f"INTG-{issue.sequence_id}", f"INTG-{other_issue.sequence_id}"]
    assert "_match_text" not in response.data["pull_requests"][0]
    assert "secret body" not in str(response.data)
    assert "github-secret-token" not in str(response.data)

    issue_response = api_client.get(issue_pr_url)
    assert issue_response.status_code == 200
    assert len(issue_response.data["pull_requests"]) == 1
    assert issue_response.data["pull_requests"][0]["number"] == 7
    assert issue_response.data["pull_requests"][0]["linked_work_items"][0]["identifier"] == (
        f"INTG-{issue.sequence_id}"
    )

    assert api_client.get(f"{pr_url}?page=0").status_code == 400

    api_client.force_authenticate(user=member_user)
    assert api_client.get(pr_url).status_code == 403
    api_client.force_authenticate(user=outsider)
    assert api_client.get(pr_url).status_code == 403
    # Detail endpoints carrying issue_id hide non-member work items with 404.
    assert api_client.get(issue_pr_url).status_code == 404


@pytest.mark.django_db
def test_github_pull_requests_allow_workspace_admin_without_project_membership(
    api_client, workspace, create_user, project, monkeypatch
):
    admin = User.objects.create(
        email="workspace-admin-only@plane.test",
        username="workspace-admin-only",
        first_name="Workspace",
        last_name="Admin",
    )
    WorkspaceMember.objects.create(workspace=workspace, member=admin, role=20)
    api_client.force_authenticate(user=create_user)
    integration_id = _connect_github(api_client, monkeypatch).data["id"]
    monkeypatch.setattr(
        "plane.app.views.integration._get_github_repository",
        lambda token, owner, name: _github_repo(owner=owner, name=name),
    )
    sync_url = (
        f"/api/workspaces/test-workspace/projects/{project.id}/workspace-integrations/"
        f"{integration_id}/github-repository-sync/"
    )
    api_client.force_authenticate(user=admin)
    assert (
        api_client.post(
            sync_url, {"owner": "octo", "name": "repo", "repository_id": 101}, format="json"
        ).status_code
        == 201
    )
    issue = _create_issue(project, workspace, create_user)
    monkeypatch.setattr(
        "plane.app.views.integration._workspace_github_pull_requests",
        lambda integration, repository, page: [_pull_request(number=9)],
    )
    pr_url = f"/api/workspaces/test-workspace/projects/{project.id}/github-pull-requests/"
    assert api_client.get(pr_url).status_code == 200
    issue_pr_url = f"/api/workspaces/test-workspace/projects/{project.id}/issues/{issue.id}/github-pull-requests/"
    assert api_client.get(issue_pr_url).status_code == 200
    assert api_client.delete(f"{sync_url}{_github_sync_id(api_client, sync_url)}/").status_code == 204


def _github_sync_id(api_client, sync_url):
    response = api_client.get(sync_url)
    assert response.status_code == 200
    return response.data[0]["id"]


@pytest.mark.django_db
def test_github_pull_requests_need_linked_repo_and_valid_issue(
    api_client, workspace, create_user, project, second_project, monkeypatch
):
    api_client.force_authenticate(user=create_user)
    pr_url = f"/api/workspaces/test-workspace/projects/{project.id}/github-pull-requests/"
    assert api_client.get(pr_url).status_code == 404
    issue = _create_issue(second_project, workspace, create_user)
    issue_url = (
        f"/api/workspaces/test-workspace/projects/{project.id}/issues/"
        f"{issue.id}/github-pull-requests/"
    )
    assert api_client.get(issue_url).status_code == 404


def test_github_pull_request_normalization_validates_fields(monkeypatch):
    from plane.app.views import integration as integration_view

    raw = {
        "number": 12,
        "title": "Fix\x00 login",
        "state": "closed",
        "draft": False,
        "user": {"login": "octo"},
        "html_url": "https://github.com/octo/repo/pull/12",
        "head": {"ref": "hrms-4-login"},
        "base": {"ref": "main"},
        "body": "Closes HRMS-4",
        "created_at": "2026-12-20T10:00:00Z",
        "updated_at": "2026-12-20T11:00:00Z",
        "merged_at": "2026-12-20T12:00:00Z",
    }
    normalized = integration_view._normalize_github_pull_request(raw)
    assert normalized["number"] == 12
    assert normalized["title"] == "Fix login"
    assert normalized["state"] == "merged"
    assert normalized["author"] == "octo"
    assert normalized["source_branch"] == "hrms-4-login"
    assert "hrms-4" in normalized["_match_text"]
    assert normalized["merged_at"] == "2026-12-20T12:00:00Z"

    for bad_url in (
        "http://github.com/octo/repo/pull/12",
        "https://evil.example/octo/repo/pull/12",
        "https://github.com.evil.example/octo/repo/pull/12",
        "javascript:alert(1)",
        "https://user:pass@github.com/octo/repo/pull/12",
        "https://github.com/octo/repo/pull/12?next=https://evil.example",
    ):
        bad = dict(raw, html_url=bad_url)
        with pytest.raises(integration_view.ProviderError):
            integration_view._normalize_github_pull_request(bad)

    for bad_number in (0, -1, True, "12", None):
        with pytest.raises(integration_view.ProviderError):
            integration_view._normalize_github_pull_request(dict(raw, number=bad_number))
    with pytest.raises(integration_view.ProviderError):
        integration_view._normalize_github_pull_request(dict(raw, title="  "))


def test_github_pull_request_listing_uses_fixed_endpoint(monkeypatch):
    from plane.app.views import integration as integration_view

    class FakeResponse:
        status_code = 200

        def json(self):
            return [
                {
                    "number": 3,
                    "title": "Add pull request view",
                    "state": "open",
                    "user": {"login": "octo"},
                    "html_url": "https://github.com/octo/repo/pull/3",
                    "head": {"ref": "feature-pr"},
                    "base": {"ref": "main"},
                    "body": "",
                    "created_at": "2026-12-20T10:00:00Z",
                    "updated_at": "2026-12-20T11:00:00Z",
                    "merged_at": None,
                }
            ]

    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(integration_view.requests, "get", fake_get)
    items = integration_view._list_github_pull_requests("secret-token", "octo", "repo", 2)
    assert captured["url"] == "https://api.github.com/repos/octo/repo/pulls"
    assert captured["headers"]["Authorization"] == "Bearer secret-token"
    assert captured["params"]["state"] == "all"
    assert captured["params"]["per_page"] == integration_view.PR_PAGE_SIZE
    assert captured["params"]["page"] == 2
    assert captured["timeout"] == (10, 30)
    assert len(items) == 1
    assert items[0]["number"] == 3
    assert "secret-token" not in str(items)

    with pytest.raises(integration_view.ProviderError):
        integration_view._list_github_pull_requests("secret-token", "../evil", "repo", 1)


def test_gitlab_host_rejects_unsafe_url(monkeypatch):
    from plane.app.views import integration as integration_view

    monkeypatch.setattr(
        integration_view,
        "get_configuration_value",
        lambda items: ["ftp://user:pass@gitlab.example.com"],
    )
    with pytest.raises(integration_view.ProviderError):
        integration_view._gitlab_base_url()


def _gitlab_merge_request(iid=5, title="Fix login", match="", state="open"):
    return {
        "number": iid,
        "title": title,
        "state": state,
        "draft": False,
        "author": "gitlab-user",
        "url": f"https://gitlab.com/group/project/-/merge_requests/{iid}",
        "source_branch": "intg-1-fix",
        "target_branch": "main",
        "created_at": "2026-12-20T10:00:00.000Z",
        "updated_at": "2026-12-20T11:00:00.000Z",
        "merged_at": None,
        "_match_text": match,
    }


@pytest.mark.django_db
def test_gitlab_merge_requests_link_work_items_and_hide_private_fields(
    api_client, workspace, create_user, project, member_user, outsider, monkeypatch
):
    api_client.force_authenticate(user=create_user)
    integration_id = _connect_gitlab(api_client, monkeypatch).data["id"]
    monkeypatch.setattr(
        "plane.app.views.integration._get_gitlab_project",
        lambda token, project_id: _gitlab_project(project_id=project_id),
    )
    sync_url = (
        f"/api/workspaces/test-workspace/projects/{project.id}/workspace-integrations/"
        f"{integration_id}/gitlab-project-sync/"
    )
    assert api_client.post(sync_url, {"repository_id": 202}, format="json").status_code == 201
    issue = _create_issue(project, workspace, create_user)
    other_issue = _create_issue(project, workspace, create_user, name="Other work")
    mr_url = f"/api/workspaces/test-workspace/projects/{project.id}/gitlab-merge-requests/"
    issue_mr_url = (
        f"/api/workspaces/test-workspace/projects/{project.id}/issues/"
        f"{issue.id}/gitlab-merge-requests/"
    )
    mrs = [
        _gitlab_merge_request(
            iid=7,
            match=f"intg-{issue.sequence_id} fix login intg-{other_issue.sequence_id} secret description",
        ),
        _gitlab_merge_request(iid=8, title="Unrelated change", match="nothing linked"),
    ]
    monkeypatch.setattr(
        "plane.app.views.integration._workspace_gitlab_merge_requests",
        lambda integration, sync, page: [dict(item) for item in mrs],
    )

    response = api_client.get(mr_url)
    assert response.status_code == 200
    assert response.data["repository"]["full_name"] == "group/project"
    assert len(response.data["pull_requests"]) == 2
    linked_codes = [
        item["identifier"] for item in response.data["pull_requests"][0]["linked_work_items"]
    ]
    assert linked_codes == [f"INTG-{issue.sequence_id}", f"INTG-{other_issue.sequence_id}"]
    assert "_match_text" not in response.data["pull_requests"][0]
    assert "secret description" not in str(response.data)
    assert "gitlab-secret-token" not in str(response.data)

    issue_response = api_client.get(issue_mr_url)
    assert issue_response.status_code == 200
    assert len(issue_response.data["pull_requests"]) == 1
    assert issue_response.data["pull_requests"][0]["number"] == 7
    assert issue_response.data["pull_requests"][0]["linked_work_items"][0]["identifier"] == (
        f"INTG-{issue.sequence_id}"
    )

    assert api_client.get(f"{mr_url}?page=0").status_code == 400

    api_client.force_authenticate(user=member_user)
    assert api_client.get(mr_url).status_code == 403
    # Detail endpoints carrying issue_id hide non-member work items with 404.
    assert api_client.get(issue_mr_url).status_code == 404
    api_client.force_authenticate(user=outsider)
    assert api_client.get(mr_url).status_code == 403
    assert api_client.get(issue_mr_url).status_code == 404


@pytest.mark.django_db
def test_gitlab_merge_requests_need_linked_project_and_valid_issue(
    api_client, workspace, create_user, project, second_project, monkeypatch
):
    api_client.force_authenticate(user=create_user)
    mr_url = f"/api/workspaces/test-workspace/projects/{project.id}/gitlab-merge-requests/"
    assert api_client.get(mr_url).status_code == 404
    issue = _create_issue(second_project, workspace, create_user)
    issue_url = (
        f"/api/workspaces/test-workspace/projects/{project.id}/issues/"
        f"{issue.id}/gitlab-merge-requests/"
    )
    assert api_client.get(issue_url).status_code == 404


def test_gitlab_merge_request_normalization_validates_fields(monkeypatch):
    from plane.app.views import integration as integration_view

    monkeypatch.setattr(integration_view, "_gitlab_base_url", lambda: "https://gitlab.example.com")
    raw = {
        "iid": 12,
        "title": "Fix\x00 login",
        "description": "Closes HRMS-4",
        "state": "opened",
        "draft": False,
        "author": {"username": "gitlab-user"},
        "source_branch": "hrms-4-login",
        "target_branch": "main",
        "web_url": "https://gitlab.example.com/group/project/-/merge_requests/12",
        "created_at": "2026-12-20T10:00:00.000Z",
        "updated_at": "2026-12-20T11:00:00.000+00:00",
        "merged_at": "2026-12-20T12:00:00.000Z",
    }
    normalized = integration_view._normalize_gitlab_merge_request(raw)
    assert normalized["number"] == 12
    assert normalized["title"] == "Fix login"
    assert normalized["state"] == "merged"
    assert normalized["author"] == "gitlab-user"
    assert normalized["source_branch"] == "hrms-4-login"
    assert normalized["updated_at"] == "2026-12-20T11:00:00.000+00:00"
    assert "hrms-4" in normalized["_match_text"]

    draft = integration_view._normalize_gitlab_merge_request(
        dict(raw, merged_at=None, draft=True, state="opened")
    )
    assert draft["state"] == "open"
    assert draft["draft"] is True

    for bad_url in (
        "http://gitlab.example.com/group/project/-/merge_requests/12",
        "https://evil.example/group/project/-/merge_requests/12",
        "https://gitlab.example.com.evil.example/group/project/-/merge_requests/12",
        "javascript:alert(1)",
        "https://user:pass@gitlab.example.com/group/project/-/merge_requests/12",
        "https://gitlab.example.com/group/project/-/merge_requests/12?next=https://evil.example",
    ):
        with pytest.raises(integration_view.ProviderError):
            integration_view._normalize_gitlab_merge_request(dict(raw, web_url=bad_url))

    for bad_iid in (0, -1, True, "12", None):
        with pytest.raises(integration_view.ProviderError):
            integration_view._normalize_gitlab_merge_request(dict(raw, iid=bad_iid))
    with pytest.raises(integration_view.ProviderError):
        integration_view._normalize_gitlab_merge_request(dict(raw, title="  "))


def test_gitlab_merge_request_listing_uses_fixed_endpoint(monkeypatch):
    from plane.app.views import integration as integration_view

    class FakeResponse:
        status_code = 200

        def json(self):
            return [
                {
                    "iid": 3,
                    "title": "Add merge request view",
                    "description": "",
                    "state": "opened",
                    "draft": False,
                    "author": {"username": "gitlab-user"},
                    "source_branch": "feature-mr",
                    "target_branch": "main",
                    "web_url": "https://gitlab.example.com/group/project/-/merge_requests/3",
                    "created_at": "2026-12-20T10:00:00.000Z",
                    "updated_at": "2026-12-20T11:00:00.000Z",
                    "merged_at": None,
                }
            ]

    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr(integration_view, "_gitlab_base_url", lambda: "https://gitlab.example.com")
    monkeypatch.setattr(integration_view.requests, "get", fake_get)
    items = integration_view._list_gitlab_merge_requests("secret-token", 202, 2)
    assert captured["url"] == "https://gitlab.example.com/api/v4/projects/202/merge_requests"
    assert captured["headers"]["PRIVATE-TOKEN"] == "secret-token"
    assert captured["params"]["state"] == "all"
    assert captured["params"]["scope"] == "all"
    assert captured["params"]["per_page"] == integration_view.PR_PAGE_SIZE
    assert captured["params"]["page"] == 2
    assert captured["timeout"] == (10, 30)
    assert len(items) == 1
    assert items[0]["number"] == 3
    assert "secret-token" not in str(items)

    for bad_project_id in (0, -1, True, "202", None):
        with pytest.raises(integration_view.ProviderError):
            integration_view._list_gitlab_merge_requests("secret-token", bad_project_id, 1)
