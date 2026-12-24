# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Security fixes from the code review: no data across workspaces or projects,
stored token hashes are not tokens, rate limits use the proxy-added address."""

from uuid import uuid4

import pytest
from django.test import RequestFactory
from django.urls import reverse
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.test import APIClient

from plane.api.middleware.api_authentication import APIKeyAuthentication as ApiV1KeyAuthentication
from plane.api.rate_limit import _client_ip
from plane.app.middleware.api_authentication import APIKeyAuthentication as AppKeyAuthentication
from plane.db.models import (
    APIToken,
    ExternalAccountIntegration,
    ExternalRepository,
    ExternalWebhookEvent,
    Issue,
    IssueLabel,
    Label,
    Module,
    Project,
    ProjectMember,
    State,
    User,
    Workspace,
    WorkspaceMember,
)

pytestmark = pytest.mark.contract

ADMIN = 20


def _project(workspace, owner, identifier):
    project = Project.objects.create(name=f"Project {identifier}", identifier=identifier, workspace=workspace, created_by=owner)
    ProjectMember.objects.create(workspace=workspace, project=project, member=owner, role=ADMIN)
    State.objects.create(name="Todo", project=project, workspace=workspace, group="unstarted", default=True)
    return project


def _other_workspace():
    suffix = uuid4().hex[:8]
    owner = User.objects.create(email=f"other-{suffix}@example.invalid", username=f"other_{suffix}")
    other = Workspace.objects.create(name=f"Other {suffix}", slug=f"other-{suffix}", owner=owner)
    WorkspaceMember.objects.create(workspace=other, member=owner, role=ADMIN)
    return other, owner


@pytest.fixture
def setup(db, workspace, create_user):
    client = APIClient()
    client.force_authenticate(user=create_user)
    return {"workspace": workspace, "admin": create_user, "client": client, "project": _project(workspace, create_user, "SEC")}


def test_initiative_cannot_link_records_of_another_workspace_or_project(setup):
    workspace, project, client = setup["workspace"], setup["project"], setup["client"]
    other_ws, other_owner = _other_workspace()
    other_project = _project(other_ws, other_owner, "OTH")
    foreign_module = Module.objects.create(name="Foreign", project=other_project, workspace=other_ws)
    sibling = _project(workspace, setup["admin"], "SIB")
    sibling_module = Module.objects.create(name="Sibling", project=sibling, workspace=workspace)
    own_module = Module.objects.create(name="Own", project=project, workspace=workspace)
    url = reverse("initiatives", kwargs={"slug": workspace.slug, "project_id": project.id})

    for bad in ({"module_ids": [str(foreign_module.id)]}, {"module_ids": [str(sibling_module.id)]}, {"owner": str(other_owner.id)}):
        response = client.post(url, {"name": "Leak", **bad}, format="json")
        assert response.status_code == 400, (bad, response.data)

    ok = client.post(url, {"name": "Fine", "module_ids": [str(own_module.id)], "owner": str(setup["admin"].id)}, format="json")
    assert ok.status_code == 201, ok.data


def test_label_merge_stays_inside_the_url_project(setup):
    workspace, project, client = setup["workspace"], setup["project"], setup["client"]
    other_owner = User.objects.create(email=f"o-{uuid4().hex[:8]}@example.invalid", username=f"o_{uuid4().hex[:8]}")
    WorkspaceMember.objects.create(workspace=workspace, member=other_owner, role=ADMIN)
    private = _project(workspace, other_owner, "PRV")  # the admin of SEC is not a member here
    target = Label.objects.create(name="bug", project=project, workspace=workspace)
    foreign = Label.objects.create(name="Bug", project=private, workspace=workspace)
    item = Issue.objects.create(name="private item", project=private, workspace=workspace)
    IssueLabel.objects.create(issue=item, label=foreign, project=private, workspace=workspace)
    url = reverse("project-issue-labels-merge", kwargs={"slug": workspace.slug, "project_id": project.id})

    response = client.post(url, {"target_id": str(target.id), "source_ids": [str(foreign.id)], "preview": False}, format="json")

    assert response.status_code in (200, 400)
    assert response.data.get("merged") is not True
    assert str(item.id) not in str(response.data)
    assert Label.objects.filter(pk=foreign.pk).exists()
    assert IssueLabel.objects.get(issue=item).label_id == foreign.id

    # A target in another project is not found either.
    bad_target = client.post(url, {"target_id": str(foreign.id), "source_ids": [str(target.id)]}, format="json")
    assert bad_target.status_code == 400


def test_webhook_event_list_never_shows_other_workspaces_events(setup):
    workspace, client = setup["workspace"], setup["client"]
    integration = ExternalAccountIntegration.objects.create(
        workspace=workspace, provider="github", provider_account_id="1", is_active=True
    )
    ExternalRepository.objects.create(
        workspace=workspace, integration=integration, provider="github", external_id="r1", full_name="acme/app"
    )
    own = ExternalWebhookEvent.objects.create(
        workspace=workspace, integration=integration, provider="github", event_type="push", detail="acme/app push"
    )
    other_ws, _owner = _other_workspace()
    leaked = ExternalWebhookEvent.objects.create(
        workspace=other_ws, provider="github", event_type="push", detail="acme/app secret push"
    )
    url = reverse("integration-webhook-events", kwargs={"slug": workspace.slug, "provider": "github"})

    response = client.get(url)

    assert response.status_code == 200, response.data
    ids = {str(row["id"]) for row in response.data}
    assert str(own.id) in ids
    assert str(leaked.id) not in ids


@pytest.mark.parametrize("auth_class", [ApiV1KeyAuthentication, AppKeyAuthentication])
def test_a_stored_token_hash_is_not_a_token(setup, auth_class):
    token = APIToken.objects.create(user=setup["admin"], workspace=setup["workspace"])
    plaintext = token._plaintext_token
    token.refresh_from_db()
    assert token.token != plaintext  # only the hash is stored

    for stored_value in (token.token, token.token_hash):
        with pytest.raises(AuthenticationFailed):
            auth_class().resolve_api_token(stored_value)
    assert auth_class().resolve_api_token(plaintext).pk == token.pk


@pytest.mark.parametrize("auth_class", [ApiV1KeyAuthentication, AppKeyAuthentication])
def test_older_plain_tokens_without_a_hash_keep_working(setup, auth_class):
    token = APIToken.objects.create(user=setup["admin"], workspace=setup["workspace"])
    legacy_value = f"legacy-{uuid4().hex}"
    APIToken.objects.filter(pk=token.pk).update(token=legacy_value, token_hash=None)

    assert auth_class().resolve_api_token(legacy_value) is not None


def test_rate_limit_address_ignores_forged_forwarded_for_entries():
    factory = RequestFactory()
    real = "203.0.113.9"
    seen = {
        _client_ip(factory.get("/", HTTP_X_FORWARDED_FOR=f"{forged}, {real}"))
        for forged in ("1.1.1.1", "2.2.2.2", "10.0.0.1, 8.8.8.8")
    }
    assert seen == {real}
    assert _client_ip(factory.get("/", REMOTE_ADDR="198.51.100.7")) == "198.51.100.7"
