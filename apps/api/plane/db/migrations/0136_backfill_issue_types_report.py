# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Report work items without a type in projects with work item types enabled (PLN-004).

This migration changes no data. Giving existing work items a type is a deliberate,
per-project step done with the existing command, after a backup and on a copy of the
database first:

    python manage.py backfill_issue_types --workspace <slug> --project <IDENTIFIER> --dry-run

The report is printed and logged as JSON: ``{projects, scanned, untyped,
already_typed, untyped_with_bug_label, projects_without_default_type}``. Deleted,
archived and draft work items are not counted.
"""

import json
import logging

from django.db import migrations

logger = logging.getLogger("plane.migrations")

BATCH_SIZE = 500
BUG_LABEL = "type: bug"


def report_untyped_issues(apps, schema_editor):
    Project = apps.get_model("db", "Project")
    ProjectIssueType = apps.get_model("db", "ProjectIssueType")
    Issue = apps.get_model("db", "Issue")
    IssueLabel = apps.get_model("db", "IssueLabel")
    Label = apps.get_model("db", "Label")

    report = {
        "projects": 0,
        "scanned": 0,
        "untyped": 0,
        "already_typed": 0,
        "untyped_with_bug_label": 0,
        "projects_without_default_type": 0,
    }

    for project in Project.objects.filter(is_issue_type_enabled=True).iterator(chunk_size=BATCH_SIZE):
        report["projects"] += 1
        if not ProjectIssueType.objects.filter(
            project_id=project.pk, is_default=True, deleted_at__isnull=True
        ).exists():
            report["projects_without_default_type"] += 1

        items = Issue._base_manager.filter(
            project_id=project.pk,
            deleted_at__isnull=True,
            archived_at__isnull=True,
            is_draft=False,
        )
        untyped = items.filter(type_id__isnull=True)
        report["scanned"] += items.count()
        report["untyped"] += untyped.count()
        report["already_typed"] += items.filter(type_id__isnull=False).count()

        label_ids = Label.objects.filter(
            project_id=project.pk,
            name__iexact=BUG_LABEL,
            deleted_at__isnull=True,
        ).values_list("pk", flat=True)
        report["untyped_with_bug_label"] += (
            IssueLabel.objects.filter(
                issue_id__in=untyped.values("pk"),
                label_id__in=label_ids,
                deleted_at__isnull=True,
            )
            .values("issue_id")
            .distinct()
            .count()
        )

    message = json.dumps(report, sort_keys=True)
    logger.info("backfill_issue_types report (no data changed) %s", message)
    print(f"backfill_issue_types {message}")
    if report["untyped"]:
        print(
            "backfill_issue_types: work items without a type were found and left as they"
            " are. To give them a type, run the backfill_issue_types command per project"
            " after a backup (start with --dry-run)."
        )


class Migration(migrations.Migration):
    dependencies = [("db", "0135_label_parent_set_null")]

    operations = [migrations.RunPython(report_untyped_issues, migrations.RunPython.noop)]
