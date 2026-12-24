# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import json
import zipfile
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from plane.app.utils.docx_issue_drafts import (
    MAX_AI_RESPONSE_CHARS,
    DocxValidationError,
    extract_docx_text,
    parse_docx_insights,
    parse_issue_drafts,
)

WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def make_docx(xml, numbering_xml=None):
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'/>")
        archive.writestr("word/document.xml", xml)
        if numbering_xml:
            archive.writestr("word/numbering.xml", numbering_xml)
    return buffer.getvalue()


def upload_docx(content, name="requirements.docx"):
    return SimpleUploadedFile(name, content, content_type="application/octet-stream")


def test_extract_docx_text_preserves_headings_and_paragraphs():
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
    <w:document xmlns:w="{WORD_NS}"><w:body>
      <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Account access</w:t></w:r></w:p>
      <w:p><w:r><w:t>Users can reset their passwords.</w:t></w:r></w:p>
    </w:body></w:document>"""

    text = extract_docx_text(upload_docx(make_docx(xml)))

    assert text == "## Account access\n\nUsers can reset their passwords."


def test_extract_docx_text_preserves_list_table_order_and_unicode():
    xml = f"""<w:document xmlns:w="{WORD_NS}"><w:body>
      <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Employee access</w:t></w:r></w:p>
      <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="5"/></w:numPr></w:pPr><w:r><w:t>Support employee search 🔎</w:t></w:r></w:p>
      <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Role</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Permission</w:t></w:r></w:p></w:tc></w:tr>
      <w:tr><w:tc><w:p><w:r><w:t>Admin</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Can search</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
      <w:p><w:r><w:t>Final section</w:t></w:r></w:p>
    </w:body></w:document>"""
    numbering_xml = f"""<w:numbering xmlns:w="{WORD_NS}">
      <w:abstractNum w:abstractNumId="2"><w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/></w:lvl></w:abstractNum>
      <w:num w:numId="5"><w:abstractNumId w:val="2"/></w:num>
    </w:numbering>"""

    text = extract_docx_text(upload_docx(make_docx(xml, numbering_xml)))

    assert text == (
        "## Employee access\n\n• Support employee search 🔎\n\n"
        "Table:\n| Role | Permission |\n| Admin | Can search |\n\nFinal section"
    )


def test_extract_docx_text_rejects_empty_valid_document():
    xml = f'<w:document xmlns:w="{WORD_NS}"><w:body/></w:document>'

    with pytest.raises(DocxValidationError, match="No readable text"):
        extract_docx_text(upload_docx(make_docx(xml)))


def test_extract_docx_text_rejects_invalid_content_type():
    with pytest.raises(DocxValidationError, match="valid Word document"):
        extract_docx_text(
            SimpleUploadedFile("requirements.docx", make_docx("<xml/>"), content_type="text/plain")
        )


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("requirements.doc", b"not a docx", "Upload a Word document"),
        ("requirements.docx", b"not a zip", "not a valid .docx"),
        ("requirements.docx", make_docx("<broken>"), "content could not be read"),
        (
            "requirements.docx",
            make_docx(f'<!DOCTYPE w:document [<!ENTITY x "bad">]><w:document xmlns:w="{WORD_NS}"/>'),
            "unsupported XML declarations",
        ),
    ],
)
def test_extract_docx_text_rejects_unsafe_or_invalid_documents(name, content, message):
    with pytest.raises(DocxValidationError, match=message):
        extract_docx_text(upload_docx(content, name))


def test_extract_docx_text_rejects_oversized_upload():
    file = upload_docx(b"x" * (5 * 1024 * 1024 + 1))

    with pytest.raises(DocxValidationError, match="5 MB or smaller"):
        extract_docx_text(file)


def test_parse_issue_drafts_maps_only_existing_project_options_and_deduplicates():
    model_response = json.dumps(
        {
            "issues": [
                {
                    "title": "Add password reset",
                    "description": "Provide an email-based reset flow.",
                    "acceptance_criteria": ["User receives a reset link"],
                    "type_name": "Task",
                    "priority": "high",
                    "label_names": ["Security", "Invented label"],
                    "source_reference": "Account access",
                },
                {
                    "title": "ADD PASSWORD RESET",
                    "description": "Duplicate",
                },
                {
                    "title": "Audit session expiry",
                    "description": "Check session expiry.",
                    "type_name": "Unknown type",
                    "priority": "highest",
                    "label_names": ["Unknown label"],
                },
            ]
        }
    )

    drafts = parse_issue_drafts(
        model_response,
        [{"id": "type-task", "name": "Task"}],
        [{"id": "label-security", "name": "Security"}],
    )

    assert len(drafts) == 2
    assert drafts[0]["type_id"] == "type-task"
    assert drafts[0]["labels"] == [{"id": "label-security", "name": "Security"}]
    assert drafts[0]["source_reference"] == "Account access"
    assert drafts[1]["type_id"] == "type-task"
    assert drafts[1]["type_name"] == "Task"
    assert drafts[1]["priority"] == "none"
    assert drafts[1]["labels"] == []


TYPES = [
    {"id": "type-bug", "name": "Bug"},
    {"id": "type-task", "name": "Task"},
    {"id": "type-story", "name": "Story"},
    {"id": "type-epic", "name": "Epic"},
]


def test_parse_issue_drafts_selects_story_task_bug_by_default_when_ai_leaves_type_empty():
    model_response = json.dumps(
        {
            "issues": [
                {
                    "title": "App crashes when saving the profile form",
                    "description": "Saving the form throws an error and loses data.",
                    "type_name": None,
                },
                {
                    "title": "Add password reset by email",
                    "description": "Users can request a reset link from the login screen.",
                    "type_name": "",
                },
                {
                    "title": "Prepare release notes",
                    "description": "Collect changes and publish the monthly summary.",
                    "type_name": "Unknown type",
                },
            ]
        }
    )

    drafts = parse_issue_drafts(model_response, TYPES, [])

    assert [draft["type_id"] for draft in drafts] == ["type-bug", "type-story", "type-task"]
    assert [draft["type_name"] for draft in drafts] == ["Bug", "Story", "Task"]


def test_parse_issue_drafts_keeps_ai_type_and_maps_aliases():
    model_response = json.dumps(
        {
            "issues": [
                {
                    "title": "Crash on login",
                    "description": "Fix the crash.",
                    "type_name": "story",
                },
                {
                    "title": "Login button is broken",
                    "description": "Users cannot sign in.",
                    "type_name": "bug",
                },
                {
                    "title": "Update onboarding docs",
                    "description": "Refresh the setup guide.",
                    "type_name": "Task",
                },
            ]
        }
    )

    drafts = parse_issue_drafts(model_response, TYPES, [])

    assert [draft["type_id"] for draft in drafts] == ["type-story", "type-bug", "type-task"]


def test_parse_issue_drafts_leaves_type_empty_when_project_has_no_issue_types():
    model_response = json.dumps(
        {"issues": [{"title": "Fix crash", "description": "App crashes.", "type_name": "Bug"}]}
    )

    drafts = parse_issue_drafts(model_response, [], [])

    assert drafts[0]["type_id"] is None
    assert drafts[0]["type_name"] == ""


@pytest.mark.parametrize("response", ["not json", "{}", '{"issues":[]}'])
def test_parse_issue_drafts_rejects_malformed_or_empty_model_output(response):
    with pytest.raises(ValueError):
        parse_issue_drafts(response, [], [])


def test_parse_issue_drafts_rejects_oversized_model_output():
    with pytest.raises(ValueError, match="too large"):
        parse_issue_drafts(" " * (MAX_AI_RESPONSE_CHARS + 1), [], [])


def test_parse_docx_insights_returns_bounded_ideas_and_marks_inferences():
    insights = parse_docx_insights(
        json.dumps(
            {
                "summary": "Customers need better visibility into support requests.",
                "ideas": [
                    {
                        "title": "Add status notifications",
                        "detail": "Notify customers when a request changes state.",
                        "category": "enhancement",
                        "basis": "inferred",
                        "source_reference": "Support request tracking",
                    },
                    {"title": "Malformed category", "detail": "Still handled safely", "category": "unknown"},
                ],
            }
        )
    )

    assert insights["summary"].startswith("Customers need")
    assert insights["ideas"][0]["basis"] == "inferred"
    assert insights["ideas"][0]["category"] == "enhancement"
    assert insights["ideas"][1]["category"] == "opportunity"
