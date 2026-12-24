# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Tests for data migration 0134_state_unique_default_per_project.

The repair runs before the "one default state per project" constraint exists, so the
test removes that constraint inside its own transaction (rolled back afterwards) to
build a project with several default states.
"""

import importlib
from datetime import timedelta

import pytest
from django.apps import apps as django_apps
from django.db import connection
from django.utils import timezone

from plane.db.models import State
from plane.tests.workflow_helpers import make_project

migration = importlib.import_module("plane.db.migrations.0134_state_unique_default_per_project")

CONSTRAINT = "state_unique_default_per_project_when_active"


def _drop_default_constraint():
    constraint = next(c for c in State._meta.constraints if c.name == CONSTRAINT)
    with connection.schema_editor() as editor:
        editor.remove_constraint(State, constraint)


@pytest.mark.unit
@pytest.mark.django_db
def test_keeps_the_default_the_app_uses_first_non_triage_by_sequence(workspace, create_user):
    project = make_project(workspace, create_user, identifier="UDS", governed=False)
    _drop_default_constraint()
    now = timezone.now()

    def state(name, sequence, created, triage=False):
        obj = State.objects.create(name=name, project=project, workspace=workspace, group="unstarted")
        State.objects.filter(pk=obj.pk).update(
            sequence=sequence, created_at=now - timedelta(days=created), is_triage=triage, default=True
        )
        return obj

    State.objects.filter(project=project).update(default=False)
    oldest_but_later = state("Oldest", sequence=90000, created=30)
    triage_first = state("Triage", sequence=1, created=20, triage=True)
    app_default = state("Used by the app", sequence=500, created=1)

    migration.keep_one_default_state(django_apps, None)

    defaults = list(State.objects.filter(project=project, default=True).values_list("pk", flat=True))
    assert defaults == [app_default.pk]
    assert not State.objects.get(pk=oldest_but_later.pk).default
    assert not State.objects.get(pk=triage_first.pk).default


@pytest.mark.unit
@pytest.mark.django_db
def test_project_with_one_default_is_unchanged(workspace, create_user):
    project = make_project(workspace, create_user, identifier="UDT", governed=False)
    before = dict(State.objects.filter(project=project).values_list("pk", "default"))

    migration.keep_one_default_state(django_apps, None)

    assert dict(State.objects.filter(project=project).values_list("pk", "default")) == before
