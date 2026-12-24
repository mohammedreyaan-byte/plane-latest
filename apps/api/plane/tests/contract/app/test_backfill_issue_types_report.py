# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Focused tests for the issue-type report migration (PLN-004).

The migration only reports. Giving work items a type is done per project with the
backfill_issue_types command, so the migration must never change data.
"""

import importlib
import json

import pytest
from django.apps import apps

from plane.db.models import Issue, IssueLabel, Label, Project, ProjectIssueType
from plane.tests.workflow_helpers import make_project

pytestmark = pytest.mark.contract

migration = importlib.import_module("plane.db.migrations.0136_backfill_issue_types_report")


def _report(capsys):
    migration.report_untyped_issues(apps, None)
    output = capsys.readouterr().out
    line = next(line for line in output.splitlines() if line.startswith("backfill_issue_types {"))
    return json.loads(line.split(" ", 1)[1])


@pytest.mark.django_db
def test_report_counts_untyped_items_changes_nothing_and_respects_the_feature_flag(
    workspace, create_user, capsys
):
    enabled = make_project(workspace, create_user, identifier="BF", governed=True)
    disabled = make_project(workspace, create_user, identifier="OFF", governed=False)
    Project.objects.filter(pk=disabled.pk).update(is_issue_type_enabled=False)

    bug_label = Label.objects.create(name="type: bug", project=enabled, workspace=workspace)
    labelled = Issue.objects.create(project=enabled, workspace=workspace, name="from label")
    plain = Issue.objects.create(project=enabled, workspace=workspace, name="no label")
    typed = Issue.objects.create(project=enabled, workspace=workspace, name="already typed")
    typed.type = ProjectIssueType.objects.get(project=enabled, is_default=True).issue_type
    typed.save(update_fields=["type", "updated_at"])
    label_link = IssueLabel.objects.create(issue=labelled, label=bug_label, project=enabled, workspace=workspace)
    # A typed item with the bug label is not counted as "untyped with bug label".
    IssueLabel.objects.create(issue=typed, label=bug_label, project=enabled, workspace=workspace)
    legacy = Issue.objects.create(project=disabled, workspace=workspace, name="legacy")
    before = dict(Issue.all_objects.values_list("pk", "type_id"))
    updated_before = dict(Issue.all_objects.values_list("pk", "updated_at"))

    first = _report(capsys)
    assert first == {
        "projects": 1,
        "scanned": 3,
        "untyped": 2,
        "already_typed": 1,
        "untyped_with_bug_label": 1,
        "projects_without_default_type": 0,
    }

    # Nothing changed: types, timestamps and the label link are untouched.
    assert dict(Issue.all_objects.values_list("pk", "type_id")) == before
    assert dict(Issue.all_objects.values_list("pk", "updated_at")) == updated_before
    labelled.refresh_from_db()
    plain.refresh_from_db()
    legacy.refresh_from_db()
    assert labelled.type_id is None
    assert plain.type_id is None
    assert legacy.type_id is None
    assert IssueLabel.objects.get(pk=label_link.pk).deleted_at is None

    # Re-runnable: the same report again.
    assert _report(capsys) == first


@pytest.mark.django_db
def test_report_skips_deleted_archived_and_draft_items(workspace, create_user, capsys):
    from django.utils import timezone

    project = make_project(workspace, create_user, identifier="BG", governed=True)
    Issue.objects.create(project=project, workspace=workspace, name="open")
    archived = Issue.objects.create(project=project, workspace=workspace, name="archived")
    draft = Issue.objects.create(project=project, workspace=workspace, name="draft")
    deleted = Issue.objects.create(project=project, workspace=workspace, name="deleted")
    Issue.all_objects.filter(pk=archived.pk).update(archived_at=timezone.now().date())
    Issue.all_objects.filter(pk=draft.pk).update(is_draft=True)
    Issue.all_objects.filter(pk=deleted.pk).update(deleted_at=timezone.now())

    report = _report(capsys)
    assert report["scanned"] == 1
    assert report["untyped"] == 1
