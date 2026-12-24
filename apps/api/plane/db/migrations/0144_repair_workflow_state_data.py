# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Repair state groups written by an old work item type seed.

Some projects had invalid or shifted state groups (Backlog stored as ``triaged``, Todo
as ``started`` and Cancelled as ``completed``). Open-work filters and reports then
skipped those states. This migration fixes the groups, only in projects that carry the
invalid ``triaged`` group.

It does not move any work item. An item whose state is not part of the workflow of its
type keeps working normally, because state changes are free (the workflow guards no
longer block normal edits). Moving such items automatically would reset open work in
project states that a workflow does not list (for example the default "To Do" or
"In Review" next to a workflow's own "Todo").
"""

from django.db import migrations

# (state name, wrong group, correct group) written by the old seed.
STATE_GROUP_FIXES = (
    ("Backlog", "triaged", "backlog"),
    ("Todo", "started", "unstarted"),
    ("Cancelled", "completed", "cancelled"),
)


def repair_workflow_state_data(apps, schema_editor):
    Project = apps.get_model("db", "Project")
    State = apps.get_model("db", "State")

    # Fix the shifted state groups, only in projects that carry the invalid group.
    project_ids = list(Project.objects.filter(is_issue_type_enabled=True).values_list("id", flat=True))
    broken_projects = set(
        State.objects.filter(
            project_id__in=project_ids, group="triaged", deleted_at__isnull=True
        ).values_list("project_id", flat=True)
    )
    for project_id in broken_projects:
        for name, old_group, new_group in STATE_GROUP_FIXES:
            State.objects.filter(
                project_id=project_id, name=name, group=old_group, deleted_at__isnull=True
            ).update(group=new_group)


class Migration(migrations.Migration):

    dependencies = [
        ("db", "0143_ai_ask_usage_log_and_feature_flag"),
    ]

    operations = [
        migrations.RunPython(repair_workflow_state_data, migrations.RunPython.noop),
    ]
