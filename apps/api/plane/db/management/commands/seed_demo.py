# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Seed a complete, realistic demo workspace for Greenmen Consulting (GMC).

    python manage.py seed_demo                       # create the demo data
    python manage.py seed_demo --admin-email me@x.com
    python manage.py seed_demo --force               # delete the demo workspace and rebuild it

Everything is created through the ORM (no emails or background jobs are triggered).
All dates are relative to "today", so the board, sprints and timeline look current.
"""

import random
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from plane.db.models import (
    Cycle,
    CycleIssue,
    Intake,
    IntakeIssue,
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueComment,
    IssueLabel,
    IssueLink,
    IssueRelation,
    IssueType,
    IssueView,
    Label,
    Module,
    ModuleIssue,
    Notification,
    Page,
    Profile,
    Project,
    ProjectIdentifier,
    ProjectMember,
    ProjectPage,
    Role,
    State,
    Sticky,
    User,
    UserFavorite,
    Workspace,
    WorkspaceMember,
)
from plane.license.models import Instance, InstanceAdmin

WORKSPACE_SLUG = "greenmen-consulting"
WORKSPACE_NAME = "Greenmen Consulting"
PASSWORD = "GmcDemo@2026"
EMAIL_DOMAIN = "gmc-demo.example.com"

# (first, last, handle, workspace role, job title)
TEAM = [
    ("Ananya", "Iyer", "ananya.iyer", "admin", "Engineering Manager"),
    ("Rahul", "Menon", "rahul.menon", "developer", "Senior Backend Engineer"),
    ("Sneha", "Kapoor", "sneha.kapoor", "developer", "Frontend Engineer"),
    ("Karthik", "Subramanian", "karthik.subramanian", "qa", "QA Lead"),
    ("Divya", "Nair", "divya.nair", "member", "Product Owner"),
    ("Arjun", "Patel", "arjun.patel", "developer", "DevOps Engineer"),
    ("Meera", "Joshi", "meera.joshi", "viewer", "HR Business Partner"),
]

STATES = [
    # name, group, colour, default
    ("Backlog", "backlog", "#A3A3A3", True),
    ("To Do", "unstarted", "#5E6C84", False),
    ("In Progress", "started", "#0052CC", False),
    ("In Review", "started", "#6554C0", False),
    ("Done", "completed", "#36B37E", False),
    ("Cancelled", "cancelled", "#DE350B", False),
]

LABELS = [
    ("Frontend", "#0052CC"),
    ("Backend", "#6554C0"),
    ("Design", "#E774BB"),
    ("DevOps", "#FF8B00"),
    ("Security", "#DE350B"),
    ("Documentation", "#5E6C84"),
    ("Customer Request", "#36B37E"),
]

# Each project: key, name, description, icon colour, lead index, member indexes, cycles, modules, issues, pages, views
# Issue tuple: (ref, type, title, state, priority, assignee idx, labels, start offset, due offset,
#               cycle idx or None, module idx or None, description, parent ref or None)
PROJECTS = [
    {
        "identifier": "HRMS",
        "name": "HRMS Platform",
        "description": "Employee lifecycle platform covering onboarding, leave, attendance and payroll.",
        "icon": ("Users", "#0052CC"),
        "lead": 4,
        "members": [0, 1, 2, 3, 4, 5, 6],
        "modules": [
            ("Leave Management", "in-progress", 3, "Apply, approve and track leave across policies."),
            ("Attendance and Shifts", "planned", 5, "Clock-in, shift rosters and regularisation."),
            ("Payroll Integration", "backlog", 1, "Export attendance and leave to the payroll provider."),
        ],
        "issues": [
            ("E1", "epic", "Leave management v2", "In Progress", "high", 4, ["Backend", "Frontend"], -20, 25, None, 0,
             "Redesign leave policies, balances and the approval workflow.", None),
            ("S1", "story", "Employees can apply for leave from the dashboard", "Done", "high", 2, ["Frontend"], -20, -10, 0, 0,
             "As an employee I can pick a leave type, dates and a reason, and submit the request for approval.", "E1"),
            ("S2", "story", "Managers can approve or reject leave requests", "Done", "high", 1, ["Backend"], -18, -8, 0, 0,
             "Managers get a pending list with approve/reject actions and an optional comment.", "E1"),
            ("T1", "task", "Add leave balance calculation service", "Done", "medium", 1, ["Backend"], -18, -9, 0, 0,
             "Accrual, carry-forward and encashment rules per leave policy.", "S2"),
            ("B1", "bug", "Half-day leave is counted as a full day in the balance", "In Review", "urgent", 1, ["Backend"], -4, 1, 1, 0,
             "Reproduce: apply for a half-day leave. Expected 0.5 deducted, actual 1.0.", "E1"),
            ("S3", "story", "Calendar view of team leave", "In Progress", "medium", 2, ["Frontend", "Design"], -5, 6, 1, 0,
             "Show a month calendar with who is away, filterable by team.", "E1"),
            ("T2", "task", "Write API documentation for leave endpoints", "To Do", "low", 4, ["Documentation"], -1, 8, 1, 0,
             "Document request/response schemas and error codes.", "E1"),
            ("E2", "epic", "Attendance and shift rosters", "To Do", "medium", 4, ["Backend"], 5, 45, None, 1,
             "Biometric and web check-in, shift rosters and attendance regularisation.", None),
            ("S4", "story", "Web check-in and check-out with geo-fence", "To Do", "high", 2, ["Frontend", "Security"], 8, 20, 2, 1,
             "Employees can check in from the browser only when inside the office geo-fence.", "E2"),
            ("S5", "story", "Shift roster builder for managers", "Backlog", "medium", None, ["Frontend"], None, None, None, 1,
             "Drag and drop shifts on a weekly grid with conflict warnings.", "E2"),
            ("B2", "bug", "Attendance report export fails for date ranges over 90 days", "In Progress", "high", 1, ["Backend"], -3, 2, 1, 1,
             "The export times out on large ranges. Needs pagination or an async export.", None),
            ("T3", "task", "Set up payroll provider sandbox account", "To Do", "medium", 5, ["DevOps"], 2, 10, 2, 2,
             "Request sandbox credentials and store them in the secrets manager.", None),
            ("S6", "story", "Export monthly attendance summary for payroll", "Backlog", "medium", None, ["Backend"], None, None, None, 2,
             "CSV export with paid days, LOP days and overtime hours per employee.", None),
            ("T4", "task", "Penetration test for the HRMS login flow", "Backlog", "high", 3, ["Security", "Customer Request"], None, None, None, None,
             "Engage the security team to run OWASP checks on authentication and session handling.", None),
            ("ST1", "subtask", "Unit tests for leave balance rules", "In Progress", "medium", 3, ["Backend"], -3, 2, 1, 0,
             "Cover accrual, carry-forward and negative balance edge cases.", "T1"),
            ("B3", "bug", "Date picker shows the wrong week start on Mondays", "Backlog", "low", None, ["Frontend"], None, None, None, None,
             "The locale setting is ignored when the user changes language.", None),
            ("S7", "story", "Dark mode for the employee dashboard", "Cancelled", "low", 2, ["Frontend", "Design"], -15, -5, 0, None,
             "Dropped for this release; revisit with the design system refresh.", None),
        ],
        "pages": [
            ("HRMS product requirements", "Product requirements for the HRMS platform.",
             "<h2>Overview</h2><p>The HRMS platform replaces spreadsheets for leave, attendance and onboarding across all GMC client engagements.</p>"
             "<h2>Goals</h2><ul><li>Reduce time to approve a leave request to under one working day</li><li>Give managers a real-time view of team availability</li>"
             "<li>Provide clean attendance data for payroll</li></ul><h2>Out of scope</h2><p>Payroll calculation is handled by the external provider.</p>"),
            ("Sprint planning notes", "Notes captured during sprint planning.",
             "<h2>Sprint goals</h2><ol><li>Finish leave approval workflow</li><li>Fix half-day balance defect</li><li>Start attendance geo-fence spike</li></ol>"
             "<h2>Risks</h2><ul><li>Payroll sandbox access is still pending</li><li>QA capacity is reduced in week two</li></ul>"),
            ("Release checklist", "Checklist followed for every production release.",
             "<h2>Before release</h2><ul><li>All sprint issues are in Done</li><li>Regression suite is green</li><li>Release notes are published</li></ul>"
             "<h2>After release</h2><ul><li>Monitor error rate for 30 minutes</li><li>Notify stakeholders in the project channel</li></ul>"),
        ],
        "views": [
            ("My open work items", "Everything assigned to me that is not done.", {"priority": [], "state_group": ["backlog", "unstarted", "started"]}),
            ("Urgent and high priority", "Work that needs attention first.", {"priority": ["urgent", "high"]}),
            ("Bugs", "All reported defects.", {"labels": []}),
        ],
        "intake": [
            ("Allow employees to download payslips from the dashboard", "Requested by the HR team during the quarterly review."),
            ("Add a holiday calendar per office location", "Offices in Chennai and Pune follow different holiday lists."),
            ("Single sign-on with the client identity provider", "Two enterprise clients asked for SAML sign-on."),
        ],
    },
    {
        "identifier": "CLP",
        "name": "Client Portal",
        "description": "Customer-facing portal for project status, invoices and support requests.",
        "icon": ("Globe", "#6554C0"),
        "lead": 0,
        "members": [0, 1, 2, 3, 4, 6],
        "modules": [
            ("Project Dashboard", "in-progress", 2, "Live status, milestones and burndown for each client project."),
            ("Invoices and Billing", "planned", 1, "View invoices, download PDFs and track payment status."),
            ("Support Desk", "backlog", 4, "Raise and track support tickets from the portal."),
        ],
        "issues": [
            ("E1", "epic", "Client project dashboard", "In Progress", "high", 0, ["Frontend", "Backend"], -22, 20, None, 0,
             "A single place where clients see status, milestones and risks for their engagement.", None),
            ("S1", "story", "Show milestone timeline on the dashboard", "Done", "high", 2, ["Frontend"], -22, -9, 0, 0,
             "Timeline of milestones with planned versus actual dates.", "E1"),
            ("S2", "story", "Burndown chart for the active sprint", "In Review", "medium", 2, ["Frontend"], -8, 1, 1, 0,
             "Burndown with ideal line, updated every night.", "E1"),
            ("T1", "task", "Create read-only API for project metrics", "Done", "medium", 1, ["Backend", "Security"], -21, -10, 0, 0,
             "Token-scoped endpoints that expose only the client's own projects.", "E1"),
            ("B1", "bug", "Dashboard loads slowly for clients with more than 50 projects", "In Progress", "urgent", 1, ["Backend"], -3, 2, 1, 0,
             "Query takes 8 seconds. Add an index and cache the summary.", "E1"),
            ("E2", "epic", "Invoices and billing", "To Do", "medium", 4, ["Backend"], 4, 40, None, 1,
             "Clients can view and download invoices and see payment status.", None),
            ("S3", "story", "List invoices with status filters", "To Do", "high", 2, ["Frontend"], 6, 15, 2, 1,
             "Filter by paid, due and overdue with a search by invoice number.", "E2"),
            ("S4", "story", "Download invoice as PDF", "To Do", "medium", 1, ["Backend"], 8, 18, 2, 1,
             "Generate PDFs that match the finance template.", "E2"),
            ("T2", "task", "Integrate with the accounting system webhook", "Backlog", "medium", 5, ["Backend", "DevOps"], None, None, None, 1,
             "Receive payment status updates and reflect them in the portal.", "E2"),
            ("S5", "story", "Raise a support ticket from the portal", "Backlog", "medium", None, ["Frontend", "Customer Request"], None, None, None, 2,
             "Form with category, priority and attachments.", None),
            ("B2", "bug", "Logo overflows on the mobile layout of the login page", "In Progress", "low", 2, ["Frontend", "Design"], -2, 1, 1, None,
             "On screens narrower than 360px the logo pushes the form off-screen.", None),
            ("T3", "task", "Add rate limiting to the public API", "To Do", "high", 5, ["Security", "DevOps"], 1, 7, 1, None,
             "100 requests per minute per token with a 429 response and retry-after header.", None),
            ("T4", "task", "Update brand colours and logo across the portal", "Done", "low", 2, ["Design"], -12, -8, 0, None,
             "Apply the new GMC green and the G logo mark.", None),
            ("ST1", "subtask", "Cache the project summary query", "In Progress", "high", 1, ["Backend"], -2, 1, 1, 0,
             "Cache for five minutes and invalidate on project update.", "B1"),
            ("S6", "story", "Email digest of weekly project status", "Backlog", "low", None, ["Backend", "Customer Request"], None, None, None, 0,
             "Clients can opt in to a weekly summary email.", None),
        ],
        "pages": [
            ("Client portal architecture", "How the portal is put together.",
             "<h2>Components</h2><ul><li>Single page application for the UI</li><li>Read-only metrics API with scoped tokens</li><li>Nightly job that refreshes summaries</li></ul>"
             "<h2>Security</h2><p>Every request is scoped to the client account. Tokens expire after 24 hours.</p>"),
            ("Weekly status update template", "Template used for client status reports.",
             "<h2>Summary</h2><p>One paragraph on overall progress.</p><h2>Completed this week</h2><ul><li>Item</li></ul>"
             "<h2>Planned next week</h2><ul><li>Item</li></ul><h2>Risks and decisions needed</h2><p>List blockers and who owns them.</p>"),
        ],
        "views": [
            ("Current sprint", "Everything planned for the active sprint.", {"priority": []}),
            ("Customer requests", "Work raised by clients.", {"labels": []}),
        ],
        "intake": [
            ("Let clients export all invoices as a single ZIP", "Finance contacts at two clients asked for this."),
            ("Add a French language option", "Needed for the Canadian engagement."),
        ],
    },
    {
        "identifier": "INF",
        "name": "Infrastructure and DevOps",
        "description": "Cloud infrastructure, CI/CD pipelines, monitoring and security hardening.",
        "icon": ("Server", "#FF8B00"),
        "lead": 5,
        "members": [0, 1, 3, 5],
        "modules": [
            ("CI/CD Pipeline", "in-progress", 5, "Build, test and deploy automation."),
            ("Monitoring and Alerts", "planned", 5, "Dashboards, SLOs and on-call alerting."),
        ],
        "issues": [
            ("E1", "epic", "Migrate build pipelines to the new CI platform", "In Progress", "high", 5, ["DevOps"], -18, 14, None, 0,
             "Move all repositories to the new runners with caching and parallel test jobs.", None),
            ("T1", "task", "Containerise the build agents", "Done", "high", 5, ["DevOps"], -18, -9, 0, 0,
             "Base image with Node, Python and Docker-in-Docker.", "E1"),
            ("T2", "task", "Add dependency caching to the pipelines", "In Review", "medium", 5, ["DevOps"], -6, 1, 1, 0,
             "Cut average build time from 14 minutes to under 6.", "E1"),
            ("T3", "task", "Run security scan on every pull request", "In Progress", "high", 1, ["Security", "DevOps"], -4, 3, 1, 0,
             "Dependency and container scanning with a failing gate on critical findings.", "E1"),
            ("B1", "bug", "Staging deploy fails when the database migration takes over 5 minutes", "To Do", "high", 5, ["DevOps", "Backend"], 0, 5, 1, 0,
             "Increase the deploy timeout and run migrations as a separate job.", None),
            ("E2", "epic", "Observability", "To Do", "medium", 5, ["DevOps"], 3, 35, None, 1,
             "Central logs, metrics and alerting for all services.", None),
            ("T4", "task", "Create service level objectives for the HRMS API", "To Do", "medium", 3, ["Documentation"], 5, 12, 2, 1,
             "Define availability and latency SLOs and the error budget policy.", "E2"),
            ("T5", "task", "Set up on-call rotation and escalation policy", "Backlog", "medium", None, ["DevOps"], None, None, None, 1,
             "Weekly rotation with primary and secondary responders.", "E2"),
            ("T6", "task", "Rotate production database credentials", "Backlog", "urgent", 5, ["Security"], None, None, None, None,
             "Quarterly rotation. Update the secrets manager and restart dependent services.", None),
            ("T7", "task", "Back up object storage to a second region", "Cancelled", "low", 5, ["DevOps"], -14, -6, 0, None,
             "Replaced by the managed replication feature.", None),
            ("S1", "story", "Developers can create preview environments per pull request", "Backlog", "medium", None, ["DevOps"], None, None, None, 0,
             "Spin up an ephemeral environment and post the URL on the pull request.", None),
        ],
        "pages": [
            ("Runbook: production incident response", "What to do when something breaks.",
             "<h2>Severity levels</h2><ul><li>SEV1: customer-facing outage</li><li>SEV2: degraded service</li><li>SEV3: minor issue</li></ul>"
             "<h2>First 15 minutes</h2><ol><li>Acknowledge the alert</li><li>Open an incident channel</li><li>Assign an incident commander</li></ol>"),
            ("Infrastructure overview", "Diagram and description of environments.",
             "<h2>Environments</h2><ul><li>Development: shared, rebuilt nightly</li><li>Staging: mirrors production</li><li>Production: multi-zone</li></ul>"),
        ],
        "views": [("High priority infrastructure work", "Urgent and high items across the board.", {"priority": ["urgent", "high"]})],
        "intake": [("Provide a VPN profile for contractors", "Requested by the delivery team.")],
    },
]

COMMENTS = [
    "Picked this up today. I will share a short update by end of day.",
    "Added the acceptance criteria to the description. Please review.",
    "Blocked on the sandbox credentials. I have pinged the vendor.",
    "Tested on staging and it looks good. Moving to review.",
    "Can we split this into two smaller tasks? It is bigger than we estimated.",
    "Confirmed the fix. Regression suite is green.",
    "Needs design input on the empty state before we can finish the UI.",
    "Customer asked for an update on this in the weekly call.",
]


def _p(text):
    return f'<p class="editor-paragraph-block">{text}</p>'


class Command(BaseCommand):
    help = "Seed a complete demo workspace for Greenmen Consulting."

    def add_arguments(self, parser):
        parser.add_argument("--admin-email", default=f"ananya.iyer@{EMAIL_DOMAIN}", help="Email of the workspace owner")
        parser.add_argument("--force", action="store_true", help="Delete the demo workspace first and rebuild it")
        parser.add_argument(
            "--extras-only",
            action="store_true",
            help="Only add estimates, drafts and archived items to the existing demo workspace",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        random.seed(2026)
        existing = Workspace.objects.filter(slug=WORKSPACE_SLUG).first()
        if options["extras_only"]:
            if existing is None:
                raise CommandError("Demo workspace not found. Run seed_demo first.")
            counts = self._seed_extras(existing)
            counts["creators_fixed"] = self._backfill_creators(existing)
            self.stdout.write(self.style.SUCCESS(f"Extras added: {counts}"))
            return
        if existing and not options["force"]:
            raise CommandError(f"Workspace '{WORKSPACE_SLUG}' already exists. Use --force to rebuild it.")
        if existing:
            existing.delete()

        now = timezone.now()
        today = now.date()

        users = self._create_users(options["admin_email"])
        admin = users[0]
        workspace = self._create_workspace(admin, users)
        self._configure_instance(admin)
        self._create_stickies(workspace, users)

        counts = {"issues": 0, "comments": 0, "pages": 0, "cycles": 0, "modules": 0, "views": 0}
        for spec in PROJECTS:
            project = self._create_project(workspace, spec, users)
            states = self._create_states(workspace, project, admin)
            labels = self._create_labels(workspace, project, admin)
            cycles = self._create_cycles(workspace, project, admin, now)
            modules = self._create_modules(workspace, project, spec, users)
            issues = self._create_issues(workspace, project, spec, users, states, labels, cycles, modules, now, today)
            self._create_relations_and_links(workspace, project, issues, admin)
            counts["comments"] += self._create_comments(workspace, project, issues, users)
            self._create_pages(workspace, project, spec, admin)
            self._create_views(workspace, project, spec, admin)
            self._create_intake(workspace, project, spec, states, users)
            UserFavorite.objects.get_or_create(
                user=admin, workspace=workspace, entity_type="project", entity_identifier=project.id, project=project
            )
            counts["issues"] += len(issues)
            counts["cycles"] += len(cycles)
            counts["modules"] += len(modules)
            counts["pages"] += len(spec["pages"])
            counts["views"] += len(spec["views"])
            self._create_notifications(workspace, project, issues, users)

        counts.update(self._seed_extras(workspace))
        counts["creators_fixed"] = self._backfill_creators(workspace)
        self.stdout.write(self.style.SUCCESS(f"Demo workspace '{WORKSPACE_NAME}' created: {counts}"))
        self.stdout.write(f"Sign in at the web app with: {admin.email}  /  {PASSWORD}")
        self.stdout.write("Other users: " + ", ".join(u.email for u in users[1:]) + f"  (same password: {PASSWORD})")

    # ------------------------------------------------------------------ extras
    def _seed_extras(self, workspace):
        """Estimates, archived items and drafts. Safe to run more than once."""
        from plane.db.models import DraftIssue, Estimate, EstimatePoint

        now = timezone.now()
        admin = workspace.owner
        counts = {"estimates": 0, "archived_issues": 0, "archived_cycles": 0, "archived_modules": 0, "archived_pages": 0, "drafts": 0}
        for project in Project.objects.filter(workspace=workspace):
            members = list(User.objects.filter(member_project__project=project, member_project__is_active=True))
            states = {s.name: s for s in State.objects.filter(project=project)}
            types = {t.key: t for t in IssueType.objects.filter(workspace=workspace)}

            # Estimates: Fibonacci story points, applied to stories, tasks and bugs
            if project.estimate_id is None:
                estimate = Estimate.objects.create(
                    workspace=workspace, project=project, name="Story Points", type="points",
                    description="Fibonacci story points", created_by=admin,
                )
                points = [
                    EstimatePoint.objects.create(
                        workspace=workspace, project=project, estimate=estimate, key=i, value=v, created_by=admin
                    )
                    for i, v in enumerate(["1", "2", "3", "5", "8", "13"])
                ]
                project.estimate = estimate
                project.save()
                for issue in Issue.objects.filter(project=project, archived_at__isnull=True).exclude(type__is_epic=True):
                    if not (issue.state and issue.state.is_triage):
                        Issue.objects.filter(id=issue.id).update(estimate_point=random.choice(points[:5]))
                counts["estimates"] += 1

            # Archived work items (completed / cancelled items that were archived)
            if not Issue.objects.filter(project=project, archived_at__isnull=False).exists():
                for title, state_name, days in [
                    (f"{project.name}: retire the legacy export script", "Done", 40),
                    (f"{project.name}: evaluate a third-party reporting tool", "Cancelled", 35),
                ]:
                    issue = Issue.objects.create(
                        workspace=workspace, project=project, name=title, state=states[state_name], priority="low",
                        description_html=_p("Archived after the sprint review."), type=types.get("task"),
                        created_by=random.choice(members) if members else admin,
                    )
                    Issue.all_objects.filter(id=issue.id).update(
                        archived_at=(now - timedelta(days=days)).date(), created_at=now - timedelta(days=days + 20)
                    )
                    counts["archived_issues"] += 1

            # Archived sprint, module and page
            if not Cycle.objects.filter(project=project, archived_at__isnull=False).exists():
                Cycle.objects.create(
                    workspace=workspace, project=project, name="Sprint 0", description="Initial discovery sprint.",
                    start_date=now - timedelta(days=48), end_date=now - timedelta(days=35), owned_by=admin,
                    archived_at=now - timedelta(days=20), sort_order=1000, created_by=admin,
                )
                counts["archived_cycles"] += 1
            if not Module.objects.filter(project=project, archived_at__isnull=False).exists():
                Module.objects.create(
                    workspace=workspace, project=project, name="Discovery and Planning", description="Early scoping work.",
                    status="completed", lead=admin, start_date=(now - timedelta(days=60)).date(),
                    target_date=(now - timedelta(days=30)).date(), archived_at=now - timedelta(days=15),
                    sort_order=1000, created_by=admin,
                )
                counts["archived_modules"] += 1
            if not ProjectPage.objects.filter(project=project, page__archived_at__isnull=False).exists():
                page = Page.objects.create(
                    workspace=workspace, name="Kick-off meeting notes (archived)", owned_by=admin, access=0,
                    description_html="<h2>Attendees</h2><p>Project team and client sponsors.</p><h2>Decisions</h2><ul><li>Two-week sprints</li><li>Weekly client status call</li></ul>",
                    description_json={}, archived_at=now - timedelta(days=25), created_by=admin,
                )
                ProjectPage.objects.create(project=project, page=page, workspace=workspace, created_by=admin)
                counts["archived_pages"] += 1

            # Drafts for the workspace owner
            if not DraftIssue.objects.filter(workspace=workspace, project=project, name__startswith="Follow-up from the").exists():
                for name, priority in [
                    (f"Follow-up from the {project.name} retrospective", "medium"),
                    (f"Investigate customer feedback on {project.name}", "high"),
                ]:
                    DraftIssue.objects.create(
                        workspace=workspace, project=project, name=name, priority=priority, state=states.get("Backlog"),
                        description_html=_p("Captured as a draft. Needs more detail before it becomes a work item."),
                        created_by=admin,
                    )
                    counts["drafts"] += 1
        return counts

    def _backfill_creators(self, workspace):
        """BaseModel.save() overwrites created_by with the current request user, which is empty in a
        management command. Restore the intended creators so "Reporter", drafts and "created by me" work."""
        from django.db.models import OuterRef, Subquery
        from plane.db.models import DraftIssue, IssueLabel as _IL

        admin = workspace.owner
        fixed = 0
        created_activity = IssueActivity.objects.filter(issue=OuterRef("pk"), verb="created").order_by("created_at").values("actor_id")[:1]
        fixed += Issue.all_objects.filter(workspace=workspace, created_by__isnull=True).update(created_by_id=Subquery(created_activity))
        fixed += Issue.all_objects.filter(workspace=workspace, created_by__isnull=True).update(created_by=admin)
        for comment in IssueComment.objects.filter(workspace=workspace, created_by__isnull=True).only("id", "actor_id"):
            IssueComment.objects.filter(id=comment.id).update(created_by_id=comment.actor_id)
            fixed += 1
        fixed += DraftIssue.objects.filter(workspace=workspace, created_by__isnull=True).update(created_by=admin)
        for model, owner_field in ((Page, "owned_by"), (Cycle, "owned_by"), (IssueView, "owned_by"), (Sticky, "owner")):
            for obj in model.objects.filter(workspace=workspace, created_by__isnull=True):
                model.objects.filter(id=obj.id).update(created_by_id=getattr(obj, owner_field + "_id"))
                fixed += 1
        for model in (Module, Label, State, IssueLink, IssueRelation, IssueAssignee, IssueLabel, CycleIssue, ModuleIssue, IntakeIssue, Intake, ProjectMember, WorkspaceMember, ProjectPage):
            fixed += model.objects.filter(workspace=workspace, created_by__isnull=True).update(created_by=admin)
        return fixed

    # ------------------------------------------------------------------ people
    def _create_users(self, admin_email):
        users = []
        for i, (first, last, handle, _role, title) in enumerate(TEAM):
            email = admin_email if i == 0 else f"{handle}@{EMAIL_DOMAIN}"
            user = User.objects.filter(email=email).first()
            if user is None:
                user = User(
                    email=email,
                    username=email.split("@")[0].replace(".", "_") + f"_{i}",
                    first_name=first,
                    last_name=last,
                    display_name=handle.replace(".", "_"),
                    is_active=True,
                    is_email_verified=True,
                    is_password_autoset=False,
                )
                user.set_password(PASSWORD)
                user.save()
            Profile.objects.update_or_create(
                user=user,
                defaults={
                    "is_onboarded": True,
                    "is_tour_completed": True,
                    "is_navigation_tour_completed": True,
                    "role": title,
                    "use_case": "work",
                    "onboarding_step": {
                        "profile_complete": True,
                        "workspace_create": True,
                        "workspace_invite": True,
                        "workspace_join": True,
                    },
                },
            )
            users.append(user)
        return users

    def _create_workspace(self, admin, users):
        workspace = Workspace.objects.create(
            name=WORKSPACE_NAME, slug=WORKSPACE_SLUG, owner=admin, organization_size="11-50", created_by=admin
        )
        for user, (_f, _l, _h, role_key, _t) in zip(users, TEAM):
            role = Role.objects.get(workspace__isnull=True, key=role_key)
            WorkspaceMember.objects.create(
                workspace=workspace, member=user, role=role.legacy_id, role_ref=role, is_active=True, created_by=admin
            )
        Profile.objects.filter(user__in=users).update(last_workspace_id=workspace.id)
        return workspace

    def _configure_instance(self, admin):
        instance = Instance.objects.last()
        if instance:
            instance.instance_name = "Greenmen Consulting"
            instance.is_setup_done = True
            instance.is_signup_screen_visited = True
            instance.save()
            InstanceAdmin.objects.get_or_create(user=admin, instance=instance, defaults={"role": 20})

    def _create_stickies(self, workspace, users):
        notes = [
            ("Demo checklist", "<p>Walk through: board, backlog, timeline, pages, analytics.</p>", "#FFE380"),
            ("Release on Friday", "<p>Freeze scope on Wednesday. QA sign-off Thursday noon.</p>", "#ABF5D1"),
            ("Ask client", "<p>Confirm the SAML provider and the go-live window.</p>", "#B3D4FF"),
            ("Retro ideas", "<p>Smaller stories. Earlier design review. Clearer definition of done.</p>", "#FFBDAD"),
        ]
        for i, (name, html, color) in enumerate(notes):
            Sticky.objects.create(
                workspace=workspace, owner=users[0], name=name, description_html=html,
                description_stripped=name, color=color, background_color=color, sort_order=65535 + i * 10000,
            )

    # ---------------------------------------------------------------- projects
    def _create_project(self, workspace, spec, users):
        admin = users[0]
        icon_name, icon_color = spec["icon"]
        project = Project.objects.create(
            workspace=workspace,
            name=spec["name"],
            identifier=spec["identifier"],
            description=spec["description"],
            network=2,
            project_lead=users[spec["lead"]],
            cycle_view=True,
            module_view=True,
            issue_views_view=True,
            page_view=True,
            intake_view=True,
            is_issue_type_enabled=True,
            is_time_tracking_enabled=True,
            logo_props={"in_use": "icon", "icon": {"name": icon_name, "color": icon_color}},
            created_by=admin,
        )
        ProjectIdentifier.objects.get_or_create(
            project=project, defaults={"workspace": workspace, "name": spec["identifier"]}
        )
        for idx in spec["members"]:
            ws_role = Role.objects.get(workspace__isnull=True, key=TEAM[idx][3])
            ProjectMember.objects.create(
                project=project, workspace=workspace, member=users[idx], role=ws_role.legacy_id, role_ref=ws_role,
                is_active=True, sort_order=65535, created_by=admin,
            )
        return project

    def _create_states(self, workspace, project, admin):
        states = {}
        for i, (name, group, color, default) in enumerate(STATES):
            states[name] = State.objects.create(
                workspace=workspace, project=project, name=name, group=group, color=color,
                sequence=15000 + i * 10000, default=default, created_by=admin,
            )
        states["Triage"] = State.objects.create(
            workspace=workspace, project=project, name="Triage", group="triage", color="#4E5664",
            sequence=65000, is_triage=True, created_by=admin,
        )
        project.default_state = states["Backlog"]
        project.save()
        return states

    def _create_labels(self, workspace, project, admin):
        return {
            name: Label.objects.create(
                workspace=workspace, project=project, name=name, color=color, sort_order=65535 + i * 10000, created_by=admin
            )
            for i, (name, color) in enumerate(LABELS)
        }

    def _create_cycles(self, workspace, project, admin, now):
        defs = [
            ("Sprint 1", now - timedelta(days=20), now - timedelta(days=7), "completed sprint"),
            ("Sprint 2", now - timedelta(days=6), now + timedelta(days=7), "active sprint"),
            ("Sprint 3", now + timedelta(days=8), now + timedelta(days=21), "upcoming sprint"),
        ]
        cycles = []
        for i, (name, start, end, _desc) in enumerate(defs):
            goal = ["Ship the foundation and clear the carry-over bugs.", "Deliver the current epic to review.", "Start the next epic and pay down technical debt."][i]
            cycles.append(
                Cycle.objects.create(
                    workspace=workspace, project=project, name=name, description=goal, start_date=start, end_date=end,
                    owned_by=admin, sort_order=65535 + i * 10000, created_by=admin,
                )
            )
        return cycles

    def _create_modules(self, workspace, project, spec, users):
        modules = []
        for i, (name, status, lead_idx, desc) in enumerate(spec["modules"]):
            today = timezone.now().date()
            modules.append(
                Module.objects.create(
                    workspace=workspace, project=project, name=name, description=desc, status=status,
                    lead=users[lead_idx], start_date=today - timedelta(days=15) if status == "in-progress" else today + timedelta(days=5 * i),
                    target_date=today + timedelta(days=30 + 15 * i), sort_order=65535 + i * 10000, created_by=users[0],
                )
            )
        return modules

    # ------------------------------------------------------------------ issues
    def _create_issues(self, workspace, project, spec, users, states, labels, cycles, modules, now, today):
        types = {t.key: t for t in IssueType.objects.filter(workspace=workspace)}
        by_ref = {}
        member_users = [users[i] for i in spec["members"]]
        for ref, type_key, title, state_name, priority, assignee_idx, label_names, start_off, due_off, cycle_idx, module_idx, desc, parent_ref in spec["issues"]:
            reporter = random.choice(member_users)
            issue = Issue.objects.create(
                workspace=workspace, project=project, name=title, state=states[state_name], priority=priority,
                description_html="<p class=\"editor-paragraph-block\">" + desc + "</p>"
                + "<h3>Acceptance criteria</h3><ul><li>Works for all supported roles</li><li>Covered by automated tests</li><li>Documented where relevant</li></ul>",
                start_date=today + timedelta(days=start_off) if start_off is not None else None,
                target_date=today + timedelta(days=due_off) if due_off is not None else None,
                type=types.get(type_key), parent=by_ref.get(parent_ref), created_by=reporter,
            )
            by_ref[ref] = issue
            if assignee_idx is not None:
                IssueAssignee.objects.create(issue=issue, assignee=users[assignee_idx], project=project, workspace=workspace, created_by=reporter)
            for ln in label_names:
                IssueLabel.objects.create(issue=issue, label=labels[ln], project=project, workspace=workspace, created_by=reporter)
            if cycle_idx is not None:
                CycleIssue.objects.create(issue=issue, cycle=cycles[cycle_idx], project=project, workspace=workspace, created_by=reporter)
            if module_idx is not None:
                ModuleIssue.objects.create(issue=issue, module=modules[module_idx], project=project, workspace=workspace, created_by=reporter)
            created_days_ago = random.randint(20, 28) if state_name == "Done" else random.randint(1, 18)
            created_at = now - timedelta(days=created_days_ago)
            IssueActivity.objects.create(
                issue=issue, project=project, workspace=workspace, actor=reporter, verb="created", comment="created the work item",
                created_by=reporter,
            )
            Issue.all_objects.filter(id=issue.id).update(created_at=created_at, updated_at=created_at + timedelta(days=min(created_days_ago, 3)))
            if state_name == "Done":
                Issue.all_objects.filter(id=issue.id).update(completed_at=now - timedelta(days=random.randint(2, 12)))
            if state_name not in ("Backlog",) and assignee_idx is not None:
                IssueActivity.objects.create(
                    issue=issue, project=project, workspace=workspace, actor=users[assignee_idx], verb="updated", field="state",
                    old_value="Backlog", new_value=state_name, comment=f"changed the state to {state_name}", created_by=users[assignee_idx],
                )
        return list(by_ref.values())

    def _create_relations_and_links(self, workspace, project, issues, admin):
        if len(issues) < 6:
            return
        IssueRelation.objects.create(issue=issues[4], related_issue=issues[6], relation_type="blocked_by", project=project, workspace=workspace, created_by=admin)
        IssueRelation.objects.create(issue=issues[5], related_issue=issues[3], relation_type="relates_to", project=project, workspace=workspace, created_by=admin)
        IssueLink.objects.create(issue=issues[0], project=project, workspace=workspace, title="Design specification", url="https://www.example.com/design-spec", created_by=admin)
        IssueLink.objects.create(issue=issues[1], project=project, workspace=workspace, title="API reference", url="https://www.example.com/api-reference", created_by=admin)

    def _create_comments(self, workspace, project, issues, users):
        total = 0
        for issue in issues:
            if random.random() < 0.55:
                for _ in range(random.randint(1, 3)):
                    actor = random.choice(users)
                    text = random.choice(COMMENTS)
                    IssueComment.objects.create(
                        issue=issue, project=project, workspace=workspace, actor=actor, comment_html=_p(text), created_by=actor,
                    )
                    total += 1
        return total

    # ------------------------------------------------------------ pages, views
    def _create_pages(self, workspace, project, spec, admin):
        for i, (name, _summary, html) in enumerate(spec["pages"]):
            page = Page.objects.create(
                workspace=workspace, name=name, owned_by=admin, access=0, description_html=html,
                description_json={}, sort_order=65535 + i * 10000, created_by=admin,
            )
            ProjectPage.objects.create(project=project, page=page, workspace=workspace, created_by=admin)

    def _create_views(self, workspace, project, spec, admin):
        for i, (name, desc, filters) in enumerate(spec["views"]):
            IssueView.objects.create(
                workspace=workspace, project=project, name=name, description=desc, query=filters, filters=filters,
                display_filters={"layout": "list", "group_by": "state", "order_by": "-created_at"},
                access=1, owned_by=admin, sort_order=65535 + i * 10000, created_by=admin,
            )

    def _create_intake(self, workspace, project, spec, states, users):
        intake, _ = Intake.objects.get_or_create(
            project=project, is_default=True, defaults={"name": "Intake", "workspace": workspace}
        )
        for i, (title, why) in enumerate(spec["intake"]):
            issue = Issue.objects.create(
                workspace=workspace, project=project, name=title, state=states["Triage"], priority=["medium", "low", "high"][i % 3],
                description_html=_p(why), created_by=users[4],
            )
            IntakeIssue.objects.create(
                issue=issue, intake=intake, project=project, workspace=workspace, status=-2, source="IN_APP", created_by=users[4],
            )

    def _create_notifications(self, workspace, project, issues, users):
        admin = users[0]
        for issue in issues[1:5]:
            actor = random.choice(users[1:])
            Notification.objects.create(
                workspace=workspace, project=project, sender="in_app:issue_activities:subscribed", triggered_by=actor, receiver=admin,
                entity_identifier=issue.id, entity_name="issue", title=f"{actor.first_name} updated the work item",
                data={
                    "issue": {
                        "id": str(issue.id), "name": issue.name, "identifier": project.identifier,
                        "sequence_id": issue.sequence_id, "state_name": issue.state.name, "state_group": issue.state.group,
                    },
                    "issue_activity": {
                        "id": None, "verb": "updated", "field": "state", "actor": str(actor.id),
                        "new_value": issue.state.name, "old_value": "To Do", "old_identifier": None, "new_identifier": None,
                    },
                },
            )
