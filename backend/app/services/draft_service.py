"""Services for generating and exporting legal drafts."""
from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import re
from typing import Dict, List

from ..models import Case, Document
from .gemini_client import generate_text


TEMPLATE_DEFINITIONS = {
    "legal_notice": {
        "label": "Legal Notice",
        "goal": "Draft a professional pre-litigation legal notice with factual background, legal basis, demands, and a deadline for compliance.",
        "structure": [
            "Title",
            "Date",
            "Recipient details",
            "Subject",
            "Introduction",
            "Statement of facts",
            "Legal basis",
            "Demands and relief sought",
            "Time for compliance",
            "Reservation of rights",
            "Closing signature block",
        ],
    },
    "fir_draft": {
        "label": "FIR Draft",
        "goal": "Draft an FIR-style complaint based on the case facts in a police-complaint format.",
        "structure": [
            "Title",
            "To",
            "Complainant details",
            "Accused details if known",
            "Incident overview",
            "Chronology of events",
            "Applicable offences",
            "Evidence and witnesses",
            "Prayer/request to register FIR",
            "Verification and signature block",
        ],
    },
    "affidavit": {
        "label": "Affidavit",
        "goal": "Draft a formal affidavit using a court-ready declaratory structure.",
        "structure": [
            "Title",
            "Court/forum heading",
            "Deponent details",
            "Introductory affirmation",
            "Numbered factual statements",
            "Annexure reference if needed",
            "Verification clause",
            "Place, date, and signature block",
        ],
    },
    "bail_application": {
        "label": "Bail Application",
        "goal": "Draft a realistic bail application with grounds, factual posture, and prayer.",
        "structure": [
            "Title",
            "Court heading",
            "Case reference",
            "Applicant and respondent",
            "Most respectfully submitted",
            "Brief facts",
            "Grounds for bail",
            "Undertakings",
            "Prayer",
            "Date and advocate signature block",
        ],
    },
    "contract": {
        "label": "Contract",
        "goal": "Draft a concise but realistic contract template tailored to the case facts.",
        "structure": [
            "Title",
            "Effective date",
            "Parties",
            "Recitals",
            "Definitions if needed",
            "Core obligations",
            "Consideration/payment",
            "Representations and warranties",
            "Confidentiality or liability terms if relevant",
            "Termination",
            "Dispute resolution and governing law",
            "Signature block",
        ],
    },
}


@dataclass
class DraftGenerationResult:
    """Represents a generated legal draft."""

    template_type: str
    template_label: str
    title: str
    content: str
    suggested_filename: str


def generate_legal_draft(*, case: Case, template_type: str, drafting_notes: str = "") -> DraftGenerationResult:
    """Generate a legal draft using Gemini and structured case context."""
    definition = TEMPLATE_DEFINITIONS.get(template_type)
    if not definition:
        raise ValueError("Unsupported draft template.")

    case_context = _build_case_context(case)
    prompt = _build_drafting_prompt(
        template_label=definition["label"],
        goal=definition["goal"],
        structure=definition["structure"],
        case_context=case_context,
        drafting_notes=drafting_notes.strip(),
    )

    generated = generate_text(prompt, temperature=0.3).text
    title = _extract_title(generated, fallback=definition["label"])
    suggested_filename = _slugify_filename(f"{case.case_number}-{definition['label']}")

    return DraftGenerationResult(
        template_type=template_type,
        template_label=definition["label"],
        title=title,
        content=generated,
        suggested_filename=suggested_filename,
    )


def export_draft(*, title: str, content: str, export_format: str) -> tuple[BytesIO, str, str]:
    """Export the generated draft to PDF or DOCX and return the file payload."""
    normalized_format = export_format.lower()
    safe_title = _slugify_filename(title or "legal-draft")

    if normalized_format == "docx":
        output = _build_docx(title=title, content=content)
        return output, f"{safe_title}.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    if normalized_format == "pdf":
        output = _build_pdf(title=title, content=content)
        return output, f"{safe_title}.pdf", "application/pdf"

    raise ValueError("Unsupported export format.")


def _build_case_context(case: Case) -> str:
    """Build a structured case packet for draft prompting."""
    documents = Document.query.filter_by(case_id=case.id).order_by(Document.uploaded_at.desc()).limit(3).all()
    document_summaries = _document_summaries(documents)

    return (
        f"Case Number: {case.case_number}\n"
        f"Client Name: {case.client_name}\n"
        f"Case Type: {case.case_type}\n"
        f"Status: {case.status}\n"
        f"Description: {case.description or 'No additional case description provided.'}\n"
        f"Document Highlights:\n{document_summaries}\n"
    )


def _document_summaries(documents: List[Document]) -> str:
    """Summarize the most relevant uploaded case documents for prompting."""
    if not documents:
        return "- No supporting documents have been uploaded yet."

    lines = []
    for document in documents:
        snippet = " ".join((document.text_content or "").split())[:500]
        lines.append(f"- {document.document_type or 'General'} | {document.filename}: {snippet or 'No extractable snippet available.'}")
    return "\n".join(lines)


def _build_drafting_prompt(*, template_label: str, goal: str, structure: List[str], case_context: str, drafting_notes: str) -> str:
    """Create a structured drafting prompt for Gemini."""
    notes_block = drafting_notes if drafting_notes else "No extra instructions were provided."
    sections = "\n".join(f"- {item}" for item in structure)

    return f"""You are an Indian legal drafting assistant preparing a polished draft for a lawyer demo.

Draft Type: {template_label}
Draft Goal: {goal}

Case Context:
{case_context}

Additional Lawyer Instructions:
{notes_block}

Required Structure:
{sections}

Requirements:
1. Produce a realistic, professional draft aligned with Indian legal practice.
2. Use formal legal language but keep it readable for a demo.
3. Fill in missing facts with clearly marked bracketed placeholders only when absolutely necessary.
4. Keep the draft well-structured with headings and, where useful, numbered paragraphs.
5. Do not explain the draft. Output only the final draft text.
"""


def _extract_title(content: str, fallback: str) -> str:
    """Infer a document title from the generated content."""
    for line in content.splitlines():
        cleaned = line.strip().strip(":")
        if cleaned:
            return cleaned[:120]
    return fallback


def _slugify_filename(value: str) -> str:
    """Convert a free-form title into a filesystem-safe filename stem."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return slug or "legal-draft"


def _build_docx(*, title: str, content: str) -> BytesIO:
    """Create a DOCX export from the generated content."""
    try:
        from docx import Document as DocxDocument
    except ModuleNotFoundError as exc:
        raise RuntimeError("python-docx is not installed. Add it from backend/requirements.txt to enable DOCX export.") from exc

    document = DocxDocument()
    document.add_heading(title or "Legal Draft", level=0)
    for block in content.split("\n\n"):
        paragraph = document.add_paragraph()
        paragraph.add_run(block.strip())

    output = BytesIO()
    document.save(output)
    output.seek(0)
    return output


def _build_pdf(*, title: str, content: str) -> BytesIO:
    """Create a basic PDF export from the generated content."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    except ModuleNotFoundError as exc:
        raise RuntimeError("reportlab is not installed. Add it from backend/requirements.txt to enable PDF export.") from exc

    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=A4, title=title or "Legal Draft")
    styles = getSampleStyleSheet()
    story = [Paragraph(title or "Legal Draft", styles["Title"]), Spacer(1, 12)]

    for block in content.split("\n\n"):
        safe_block = block.strip().replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")
        story.append(Paragraph(safe_block, styles["BodyText"]))
        story.append(Spacer(1, 10))

    document.build(story)
    output.seek(0)
    return output
