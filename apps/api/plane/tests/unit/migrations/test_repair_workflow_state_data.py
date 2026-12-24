# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Tests for data migration 0144_repair_workflow_state_data (state groups only).

The test suite runs with --nomigrations, so the repair function is called
directly against the current models.
"""

import importlib

import pytest
from django.apps import apps as django_apps
from django.utils import timezone

from plane.db.models import Issue, State, Workflow, WorkflowState
from plane.tests.workflow_helpers import make_issue, make_project

repair = importlib.import_module("plane.db.migrations.0144_repair_workflow_state_data").repair_workflow_state_data


def _default_workflow(project):
    """A default, active workflow of a work item type that has an initial state."""
    for workflow in Workflow.objects.filter(
        project=project, is_active=True, is_default=True, issue_type__isnull=False, deleted_at__isnull=True
    ):
        initial = WorkflowState.objects.filter(workflow=workflow, is_initial=True, deleted_at__isnull=True).first()
        if initial:
            return workflow, initial
    pytest.skip("no default workflow with an initial state was seeded")


def _state_outside(project, name, group):
    return State.objects.create(name=name, project=project, workspace=project.workspace, group=group)


@pytest.mark.unit
@pytest.mark.django_db
class TestRepairWorkflowStateData:
    def test_open_item_outside_its_workflow_is_left_where_it_is(self, workspace, create_user):
        # Open work in a project state the workflow does not list (for example the
        # default "To Do" or "In Review") must never be reset by a migration.
        project = make_project(workspace, create_user, identifier="RWA")
        workflow, initial = _default_workflow(project)
        outside = _state_outside(project, "Legacy Doing", "started")
        issue = make_issue(project, workflow.issue_type.key, state_name="Legacy Doing")
        assert issue.state_id == outside.id
        assert outside.id != initial.state_id
        updated_at = Issue.objects.get(pk=issue.pk).updated_at

        repair(django_apps, None)

        issue.refresh_from_db()
        assert issue.state_id == outside.id
        assert issue.updated_at == updated_at

    def test_finished_item_outside_its_workflow_stays_closed(self, workspace, create_user):
        project = make_project(workspace, create_user, identifier="RWB")
        workflow, _initial = _default_workflow(project)
        done = _state_outside(project, "Legacy Done", "completed")
        dropped = _state_outside(project, "Legacy Dropped", "cancelled")
        finished_at = timezone.now()
        closed = make_issue(project, workflow.issue_type.key, state_name="Legacy Done", name="Closed item")
        cancelled = make_issue(project, workflow.issue_type.key, state_name="Legacy Dropped", name="Cancelled item")
        Issue.objects.filter(pk=closed.pk).update(completed_at=finished_at)

        repair(django_apps, None)

        closed.refresh_from_db()
        cancelled.refresh_from_db()
        assert closed.state_id == done.id
        assert closed.completed_at == finished_at
        assert cancelled.state_id == dropped.id

    def test_item_already_in_its_workflow_is_not_touched(self, workspace, create_user):
        project = make_project(workspace, create_user, identifier="RWC")
        workflow, initial = _default_workflow(project)
        other = (
            WorkflowState.objects.filter(workflow=workflow, deleted_at__isnull=True)
            .exclude(pk=initial.pk)
            .select_related("state")
            .first()
        )
        if other is None:
            pytest.skip("workflow has only one state")
        issue = make_issue(project, workflow.issue_type.key, state_name=other.state.name)

        repair(django_apps, None)

        issue.refresh_from_db()
        assert issue.state_id == other.state_id

    def test_shifted_state_groups_are_fixed_only_in_affected_projects(self, workspace, create_user):
        broken = make_project(workspace, create_user, identifier="RWD")
        healthy = make_project(workspace, create_user, identifier="RWE")
        for project in (broken, healthy):
            for name in ("Backlog", "Todo", "Cancelled"):
                if not State.objects.filter(project=project, name=name).exists():
                    State.objects.create(name=name, project=project, workspace=workspace, group="backlog")
        State.objects.filter(project=broken, name="Backlog").update(group="triaged")
        State.objects.filter(project=broken, name="Todo").update(group="started")
        State.objects.filter(project=broken, name="Cancelled").update(group="completed")
        State.objects.filter(project=healthy, name="Todo").update(group="started")

        repair(django_apps, None)

        groups = dict(State.objects.filter(project=broken, name__in=["Backlog", "Todo", "Cancelled"]).values_list("name", "group"))
        assert groups == {"Backlog": "backlog", "Todo": "unstarted", "Cancelled": "cancelled"}
        # A project without the invalid "triaged" group is left as it is.
        assert State.objects.get(project=healthy, name="Todo").group == "started"
