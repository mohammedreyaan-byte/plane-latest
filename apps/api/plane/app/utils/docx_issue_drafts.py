# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Safe, in-memory extraction and validation helpers for DOCX issue drafts."""

import json
import re
import zipfile
from io import BytesIO
from xml.etree import ElementTree


MAX_DOCX_BYTES = 5 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 500
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 20 * 1024 * 1024
MAX_DOCUMENT_XML_BYTES = 5 * 1024 * 1024
MAX_EXTRACTED_TEXT_CHARS = 60_000
MAX_AI_RESPONSE_CHARS = 100_000
MAX_DRAFTS = 25

WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = f"{{{WORD_NAMESPACE}}}"
ALLOWED_PRIORITIES = {"urgent", "high", "medium", "low", "none"}


class DocxValidationError(ValueError):
    """Raised when an uploaded DOCX cannot be safely processed."""


def extract_docx_text(uploaded_file):
    """Extract paragraph text from a bounded DOCX archive without writing it to disk."""
    filename = getattr(uploaded_file, "name", "") or ""
    size = getattr(uploaded_file, "size", None)
    if not filename.lower().endswith(".docx"):
        raise DocxValidationError("Upload a Word document in .docx format.")
    if not isinstance(size, int) or size <= 0:
        raise DocxValidationError("The document is empty or could not be read.")
    if size > MAX_DOCX_BYTES:
        raise DocxValidationError("The document must be 5 MB or smaller.")
    content_type = (getattr(uploaded_file, "content_type", "") or "").lower()
    allowed_content_types = {
        "",
        "application/octet-stream",
        "application/zip",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    if content_type not in allowed_content_types:
        raise DocxValidationError("Choose a valid Word document in .docx format.")

    uploaded_file.seek(0)
    data = uploaded_file.read(MAX_DOCX_BYTES + 1)
    uploaded_file.seek(0)
    if len(data) > MAX_DOCX_BYTES:
        raise DocxValidationError("The document must be 5 MB or smaller.")
    if not data.startswith(b"PK\x03\x04"):
        raise DocxValidationError("This file is not a valid .docx document.")

    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ARCHIVE_ENTRIES:
                raise DocxValidationError("The document contains too many embedded files.")
            if sum(entry.file_size for entry in entries) > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                raise DocxValidationError("The document expands beyond the supported size limit.")
            if any(entry.flag_bits & 0x1 for entry in entries):
                raise DocxValidationError("Encrypted Word documents are not supported.")
            if "[Content_Types].xml" not in archive.namelist():
                raise DocxValidationError("This file is not a valid .docx document.")
            document_entry = archive.getinfo("word/document.xml")
            if document_entry.file_size > MAX_DOCUMENT_XML_BYTES:
                raise DocxValidationError("The document content is larger than the supported limit.")
            xml_data = archive.read(document_entry)
            numbering_data = archive.read("word/numbering.xml") if "word/numbering.xml" in archive.namelist() else None
    except DocxValidationError:
        raise
    except (KeyError, OSError, zipfile.BadZipFile, zipfile.LargeZipFile):
        raise DocxValidationError("This file is not a valid .docx document.") from None

    if b"<!DOCTYPE" in xml_data.upper() or b"<!ENTITY" in xml_data.upper():
        raise DocxValidationError("The document contains unsupported XML declarations.")

    try:
        root = ElementTree.fromstring(xml_data)
        numbering_root = ElementTree.fromstring(numbering_data) if numbering_data else None
    except ElementTree.ParseError:
        raise DocxValidationError("The document content could not be read.") from None

    if root.tag != f"{W}document":
        raise DocxValidationError("This file is not a valid .docx document.")
    body = root.find(f"{W}body")
    if body is None:
        raise DocxValidationError("This Word document has no readable body content.")

    numbering = {}
    abstract_levels = {}
    if numbering_root is not None:
        abstract_levels = {}
        for abstract in numbering_root.findall(f"{W}abstractNum"):
            abstract_id = abstract.get(f"{W}abstractNumId")
            if not abstract_id:
                continue
            for level in abstract.findall(f"{W}lvl"):
                level_id = level.get(f"{W}ilvl", "0")
                fmt = level.find(f"{W}numFmt")
                level_text = level.find(f"{W}lvlText")
                abstract_levels[(abstract_id, level_id)] = (
                    fmt.get(f"{W}val", "bullet") if fmt is not None else "bullet",
                    level_text.get(f"{W}val", "•") if level_text is not None else "•",
                )
        for num in numbering_root.findall(f"{W}num"):
            num_id = num.get(f"{W}numId")
            abstract_id = num.find(f"{W}abstractNumId")
            if num_id and abstract_id is not None:
                numbering[num_id] = abstract_id.get(f"{W}val", "")

    list_counters = {}
    paragraphs = []
    extracted_length = 0
    def paragraph_text(paragraph):
        text = "".join(node.text or "" for node in paragraph.iter(f"{W}t")).strip()
        if not text:
            return ""

        style = paragraph.find(f"{W}pPr/{W}pStyle")
        style_name = (style.get(f"{W}val", "") if style is not None else "").lower()
        if style_name.startswith("heading") or style_name == "title":
            return f"## {text}"

        num_id = paragraph.find(f"{W}pPr/{W}numPr/{W}numId")
        if num_id is None:
            return text
        num_value = num_id.get(f"{W}val", "")
        level = paragraph.find(f"{W}pPr/{W}numPr/{W}ilvl")
        level_value = level.get(f"{W}val", "0") if level is not None else "0"
        abstract_id = numbering.get(num_value)
        fmt, level_text = (
            abstract_levels.get((abstract_id, level_value), ("bullet", "•"))
            if abstract_id
            else ("bullet", "•")
        )
        if fmt in {"bullet", "none"}:
            marker = "•"
        else:
            counter_key = (num_value, level_value)
            list_counters[counter_key] = list_counters.get(counter_key, 0) + 1
            try:
                level_marker = int(level_value) + 1
            except ValueError:
                level_marker = 1
            marker = level_text.replace(f"%{level_marker}", str(list_counters[counter_key]))
            if "%" in marker:
                marker = f"{list_counters[counter_key]}."
        return f"{marker} {text}"

    def append_block(block):
        nonlocal extracted_length
        if block.tag == f"{W}p":
            value = paragraph_text(block)
        elif block.tag == f"{W}tbl":
            rows = []
            for row in block.findall(f"{W}tr"):
                cells = []
                for cell in row.findall(f"{W}tc"):
                    cell_paragraphs = [paragraph_text(child) for child in cell.iter(f"{W}p")]
                    cell_text = " ".join(text for text in cell_paragraphs if text)
                    cells.append(cell_text.replace("|", "\\|"))
                if any(cells):
                    rows.append("| " + " | ".join(cells) + " |")
            value = "Table:\n" + "\n".join(rows) if rows else ""
        else:
            value = ""
        if not value:
            return
        paragraphs.append(value)
        extracted_length += len(value) + 2
        if extracted_length > MAX_EXTRACTED_TEXT_CHARS:
            raise DocxValidationError("The document text is too long to process. Shorten it and try again.")

    for block in body:
        append_block(block)

    extracted_text = "\n\n".join(paragraphs).strip()
    if not extracted_text:
        raise DocxValidationError("No readable text was found in this document.")
    if len(extracted_text) > MAX_EXTRACTED_TEXT_CHARS:
        raise DocxValidationError("The document text is too long to process. Shorten it and try again.")
    return extracted_text


ISSUE_TYPE_ALIASES = {
    "bug": {
        "bug",
        "bugs",
        "defect",
        "defects",
        "error",
        "errors",
        "crash",
        "fix",
        "regression",
        "incident",
    },
    "story": {
        "story",
        "stories",
        "user story",
        "user stories",
        "feature",
        "features",
        "enhancement",
        "enhancements",
    },
    "task": {
        "task",
        "tasks",
        "chore",
        "chores",
        "sub-task",
        "sub-tasks",
        "subtask",
        "subtasks",
        "work item",
        "work items",
    },
    "epic": {"epic", "epics"},
}


def _normalize_type_name(name):
    if not isinstance(name, str):
        return ""
    return " ".join(name.strip().casefold().split())


def _match_issue_type(name, type_by_name):
    normalized = _normalize_type_name(name)
    if not normalized:
        return None
    if normalized in type_by_name:
        return type_by_name[normalized]
    for canonical, aliases in ISSUE_TYPE_ALIASES.items():
        if normalized in aliases:
            for candidate in (canonical, f"{canonical}s"):
                if candidate in type_by_name:
                    return type_by_name[candidate]
    return None


def _default_issue_type(title, description, type_by_name):
    """Pick a reliable Story, Task, or Bug type when the model leaves the type empty."""
    if not type_by_name:
        return None

    def pick(canonical):
        for candidate in (canonical, f"{canonical}s"):
            if candidate in type_by_name:
                return type_by_name[candidate]
        return None

    text = f"{title} {description}".casefold()
    bug_words = (
        "bug",
        "error",
        "crash",
        "broken",
        "fail",
        "fix",
        "defect",
        "regression",
        "exception",
        "timeout",
        "not working",
        "incorrect",
        "wrong",
    )
    story_words = (
        "add ",
        "allow ",
        "implement",
        "feature",
        "support",
        "enable",
        "user can",
        "build ",
        "create ",
        "new ",
        "page",
        "screen",
        "workflow",
        "requirement",
    )
    if any(word in text for word in bug_words):
        match = pick("bug")
        if match:
            return match
    if any(word in text for word in story_words):
        match = pick("story")
        if match:
            return match
    for canonical in ("task", "story", "bug"):
        match = pick(canonical)
        if match:
            return match
    return None


def parse_issue_drafts(response_text, available_types, available_labels):
    """Parse and constrain model output to safe, project-owned issue options."""
    if not isinstance(response_text, str) or len(response_text) > MAX_AI_RESPONSE_CHARS:
        raise ValueError("The AI response was too large to process. Try generating drafts again.")
    text = response_text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.IGNORECASE | re.DOTALL)
    if fenced:
        text = fenced.group(1)

    try:
        payload = json.loads(text)
    except (TypeError, json.JSONDecodeError):
        raise ValueError("The AI returned an unreadable response. Try generating drafts again.") from None

    if not isinstance(payload, dict) or not isinstance(payload.get("issues"), list):
        raise ValueError("The AI returned an unexpected response. Try generating drafts again.")

    type_by_name = {_normalize_type_name(item["name"]): item for item in available_types}
    label_by_name = {item["name"].strip().casefold(): item for item in available_labels}
    drafts = []
    seen_titles = set()
    for candidate in payload["issues"][:MAX_DRAFTS]:
        if not isinstance(candidate, dict):
            continue
        title = candidate.get("title")
        description = candidate.get("description", "")
        if not isinstance(title, str) or not isinstance(description, str):
            continue
        title = title.strip()[:180]
        description = description.strip()[:10_000]
        if not title:
            continue
        normalized_title = title.casefold()
        if normalized_title in seen_titles:
            continue
        seen_titles.add(normalized_title)

        criteria = candidate.get("acceptance_criteria", [])
        if not isinstance(criteria, list):
            criteria = []
        criteria = [item.strip()[:500] for item in criteria if isinstance(item, str) and item.strip()][:20]

        issue_type = _match_issue_type(candidate.get("type_name"), type_by_name)
        if issue_type is None:
            issue_type = _default_issue_type(title, description, type_by_name)
        priority = candidate.get("priority", "none")
        if not isinstance(priority, str) or priority.lower() not in ALLOWED_PRIORITIES:
            priority = "none"

        label_names = candidate.get("label_names", [])
        if not isinstance(label_names, list):
            label_names = []
        labels = []
        seen_label_ids = set()
        for label_name in label_names[:5]:
            label = label_by_name.get(label_name.strip().casefold()) if isinstance(label_name, str) else None
            if label and label["id"] not in seen_label_ids:
                labels.append(label)
                seen_label_ids.add(label["id"])

        source_reference = candidate.get("source_reference", "")
        if not isinstance(source_reference, str):
            source_reference = ""

        drafts.append(
            {
                "title": title,
                "description": description,
                "acceptance_criteria": criteria,
                "type_id": issue_type["id"] if issue_type else None,
                "type_name": issue_type["name"] if issue_type else "",
                "priority": priority.lower(),
                "labels": labels,
                "source_reference": source_reference.strip()[:200],
            }
        )

    if not drafts:
        raise ValueError("No usable issue drafts were returned. Add more detail to the document and try again.")
    return drafts


def parse_docx_insights(response_text):
    """Return a short AI summary and reviewable ideas without trusting model fields."""
    if not isinstance(response_text, str) or len(response_text) > MAX_AI_RESPONSE_CHARS:
        raise ValueError("The AI response was too large to process. Try generating drafts again.")
    text = response_text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.IGNORECASE | re.DOTALL)
    if fenced:
        text = fenced.group(1)
    try:
        payload = json.loads(text)
    except (TypeError, json.JSONDecodeError):
        raise ValueError("The AI returned an unreadable response. Try generating drafts again.") from None
    if not isinstance(payload, dict):
        raise ValueError("The AI returned an unexpected response. Try generating drafts again.")

    summary = payload.get("summary", "")
    if not isinstance(summary, str):
        summary = ""
    summary = summary.strip()[:2000]

    allowed_categories = {"opportunity", "risk", "question", "enhancement"}
    ideas = []
    raw_ideas = payload.get("ideas", [])
    if isinstance(raw_ideas, list):
        for candidate in raw_ideas[:8]:
            if not isinstance(candidate, dict):
                continue
            title, detail = candidate.get("title"), candidate.get("detail")
            if not isinstance(title, str) or not isinstance(detail, str) or not title.strip() or not detail.strip():
                continue
            category = candidate.get("category", "opportunity")
            if not isinstance(category, str) or category.lower() not in allowed_categories:
                category = "opportunity"
            basis = candidate.get("basis", "inferred")
            if not isinstance(basis, str) or basis not in {"stated", "inferred"}:
                basis = "inferred"
            source_reference = candidate.get("source_reference", "")
            if not isinstance(source_reference, str):
                source_reference = ""
            ideas.append(
                {
                    "title": title.strip()[:180],
                    "detail": detail.strip()[:1200],
                    "category": category.lower(),
                    "basis": basis,
                    "source_reference": source_reference.strip()[:200],
                }
            )
    return {"summary": summary, "ideas": ideas}
