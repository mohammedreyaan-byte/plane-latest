# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Functional fixes from the code review: the Slack test button, WIP limits per
work item type, no email to people removed from a project, and a clear message
when a second default state is requested."""

import importlib
from uuid import uuid4

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from plane.bgtasks.email_notification_task import send_email_notification
from plane.bgtasks.email_task import retry_failed_email_notifications
from plane.db.models import (
    EmailNotificationLog,
    ExternalAccountIntegration,
    ExternalMessageLog,
    Issue,
    Project,
    ProjectMember,
    SlackChannelSubscription,
    State,
    User,
    WorkflowState,
)
from plane.settings.redis import redis_instance
from plane.tests.workflow_helpers import client_for, make_issue, make_project, state_of
from plane.utils.workflow.transition import WorkflowError, _check_wip_limit

pytestmark = pytest.mark.contract


@pytest.mark.django_db
def test_slack_test_button_sends_and_reports_the_result(workspace, create_user, mocker):
    integration = ExternalAccountIntegration.objects.create(
        workspace=workspace, provider="slack", provider_account_id="T-TEST", account_name="Test Slack"
    )
    integration.set_access_token("xoxb-made-up-test-value")
    integration.save()
    SlackChannelSubscription.objects.create(
        workspace=workspace,
        integration=integration,
        channel_id="C-TEST",
        channel_name="engineering",
        member_count=3,
        events={},
        is_default=True,
    )
    post = mocker.patch("plane.utils.gmc_integrations.post_slack_message", return_value={"ts": "1.23"})

    response = client_for(create_user).post(
        reverse("slack-test", kwargs={"slug": workspace.slug}), {"channel_id": "C-TEST"}, format="json"
    )

    assert response.status_code == 202, response.data
    log = ExternalMessageLog.objects.get(pk=response.data["log_id"])
    assert log.status == "sent" and log.provider_message_id == "1.23"
    post.assert_called_once()



@pytest.mark.django_db
def test_slack_test_button_reports_a_refused_message_as_an_error(workspace, create_user, mocker):
    integration = ExternalAccountIntegration.objects.create(
        workspace=workspace, provider="slack", provider_account_id="T-TEST", account_name="Test Slack"
    )
    integration.set_access_token("xoxb-made-up-test-value")
    integration.save()
    SlackChannelSubscription.objects.create(
        workspace=workspace, integration=integration, channel_id="C-GONE", channel_name="old", member_count=0,
        events={}, is_default=True,
    )
    provider_error = importlib.import_module("plane.utils.gmc_integrations").ProviderAPIError
    mocker.patch("plane.utils.gmc_integrations.post_slack_message", side_effect=provider_error("channel_not_found"))

    response = client_for(create_user).post(
        reverse("slack-test", kwargs={"slug": workspace.slug}), {"channel_id": "C-GONE"}, format="json"
    )

    assert response.status_code == 400
    assert "channel_not_found" in response.data["error"]
    assert ExternalMessageLog.objects.get(pk=response.data["log_id"]).status == "failed"

def _wip_project(workspace, owner, task_limit, bug_limit):
    project = make_project(workspace, owner, governed=True)
    Project.objects.filter(pk=project.pk).update(board_wip_hard_limit=True)
    in_progress = state_of(project, "In Progress")
    for key, limit in (("task", task_limit), ("bug", bug_limit)):
        WorkflowState.objects.filter(
            workflow__project=project, workflow__issue_type__key=key, state=in_progress
        ).update(wip_limit=limit)
    return project, in_progress


@pytest.mark.django_db
def test_wip_limit_counts_only_the_items_of_that_type(workspace, create_user):
    # Bug and Task boards share the "In Progress" state but are separate columns.
    project, in_progress = _wip_project(workspace, create_user, task_limit=1, bug_limit=1)
    make_issue(project, "bug", "In Progress", name="Bug in progress")
    task = make_issue(project, "task", "Todo", name="Task to start")

    _check_wip_limit(task, in_progress)  # the bug does not fill the Task column


@pytest.mark.django_db
def test_wip_limit_still_blocks_a_full_column(workspace, create_user):
    project, in_progress = _wip_project(workspace, create_user, task_limit=1, bug_limit=None)
    make_issue(project, "task", "In Progress", name="Task in progress")
    task = make_issue(project, "task", "Todo", name="Second task")

    with pytest.raises(WorkflowError) as error:
        _check_wip_limit(task, in_progress)
    assert error.value.code == "wip_limit_reached"


@pytest.mark.django_db
@override_settings(EMAIL_DELIVERY_MAX_ATTEMPTS=3)
@pytest.mark.parametrize("still_member", [True, False])
def test_no_work_item_email_after_removal_from_the_project(workspace, create_user, mocker, still_member):
    project = make_project(workspace, create_user, governed=False)
    issue = Issue.objects.create(project=project, workspace=workspace, name="Watched", state=state_of(project, "Todo"))
    suffix = uuid4().hex[:8]
    receiver = User.objects.create(username=f"receiver-{suffix}", email=f"receiver-{suffix}@example.invalid")
    ProjectMember.objects.create(
        workspace=workspace, project=project, member=receiver, role=15, is_active=still_member
    )
    log = EmailNotificationLog.objects.create(
        receiver=receiver,
        triggered_by=create_user,
        entity_identifier=issue.id,
        entity_name="issue",
        entity="issue",
        data={},
        processed_at=timezone.now(),
        attempts=1,  # already being retried: a skip must not keep it in the retry loop
    )
    mocker.patch("plane.bgtasks.email_notification_task.is_smtp_enabled", return_value=True)
    deliver = mocker.patch("plane.bgtasks.email_notification_task.deliver_email_message", return_value=True)
    changes = {
        "issue_activity": {
            "field": "priority",
            "old_value": "low",
            "new_value": "high",
            "actor": str(create_user.id),
            "activity_time": timezone.now().isoformat(),
        }
    }
    redis = redis_instance()
    redis.set(str(issue.id), "http://localhost:3000")
    try:
        send_email_notification(
            issue_id=str(issue.id),
            notification_data={str(create_user.id): [changes]},
            receiver_id=str(receiver.id),
            email_notification_ids=[str(log.pk)],
        )
    finally:
        redis.delete(str(issue.id))

    assert deliver.called is still_member
    if not still_member:
        log.refresh_from_db()
        assert log.attempts == 3 and "no longer in the project" in log.last_error
        mocker.patch("plane.bgtasks.email_task.is_smtp_enabled", return_value=True)
        send = mocker.patch("plane.bgtasks.email_notification_task.send_email_notification")
        assert retry_failed_email_notifications() == 0
        send.delay.assert_not_called()


@pytest.mark.django_db
def test_second_default_state_gets_a_clear_message(workspace, create_user):
    project = make_project(workspace, create_user, governed=False)
    admin = client_for(create_user)
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/states/"
    current = State.objects.get(project=project, default=True)
    other = State.objects.create(name="Doing", project=project, workspace=workspace, group="started")

    created = admin.post(url, {"name": "Also default", "color": "#123456", "group": "unstarted", "default": True}, format="json")
    assert created.status_code == 400
    assert created.data["error"]["code"] == "default_state_exists"

    patched = admin.patch(f"{url}{other.id}/", {"default": True}, format="json")
    assert patched.status_code == 400
    assert patched.data["error"]["code"] == "default_state_exists"

    # Saving the current default as default is still fine.
    assert admin.patch(f"{url}{current.id}/", {"default": True}, format="json").status_code == 200
    assert State.objects.filter(project=project, default=True).count() == 1
