"""F05 improvement memo — the parts decided by code, not by a model.

The item lists below stand in for model output that names a wrong excerpt or one without a page: a
failure path a real model cannot be made to produce on demand (rule R-EV-08 allows scripted input only
for such paths; the real model is measured in tools/eval/model_quality.py improvement_memo).
"""

import pytest

from app.core import approval_state
from app.core.improvement import (COMPARABLES_NOT_AVAILABLE, DISCLAIMER, PROMPTS, SECTIONS, SYSTEM_PROMPT, Item,
                                  keep_items)

CHUNKS = [
    {"text": "Traction: 14 paying installers, $310K ARR.", "chunk_id": "c1", "document_id": "d1",
     "document_name": "deck.pdf", "page_number": 3},
    {"text": "Notes without a page.", "chunk_id": "c2", "document_id": "d2", "document_name": "notes.docx",
     "page_number": None},
]


def test_points_without_a_real_excerpt_are_dropped_and_kept_ones_are_cited():
    items = [Item(source=1, text="Show monthly growth next to the $310K ARR."),
             Item(source=7, text="An invented point about slide 7."),       # no such excerpt
             Item(source=0, text="A point naming no excerpt at all.")]
    kept = keep_items("strengths", items, CHUNKS)
    assert kept.dropped == 2 and len(kept.citations) == 1
    assert kept.content == "- Show monthly growth next to the $310K ARR. [1]"
    c = kept.citations[0]
    assert (c["source_document"], c["source_chunk_id"], c["page_number"], c["source_document_id"]) == ("deck.pdf", "c1", 3, "d1")


def test_slide_suggestions_need_an_excerpt_with_a_slide_or_page_number():
    items = [Item(source=1, text="Add the number of paying installers to the title."),
             Item(source=2, text="Rewrite the notes.")]                      # excerpt 2 has no page
    kept = keep_items("slide_suggestions", items, CHUNKS)
    assert kept.dropped == 1
    assert kept.content.startswith("- Slide/page 3: Add the number of paying installers")


def test_an_empty_section_says_so_instead_of_inventing():
    kept = keep_items("weaknesses", [Item(source=9, text="ungrounded")], CHUNKS)
    assert kept.citations == [] and kept.content == "No point in this section could be tied to your documents."


def test_fixed_sections_comparables_and_disclaimer():
    assert SECTIONS == ("strengths", "weaknesses", "slide_suggestions", "comparables", "next_steps")
    assert "comparables" not in PROMPTS                                     # no model is asked (F05-NR-03)
    assert "No companies are named" in COMPARABLES_NOT_AVAILABLE
    assert "not an investment decision" in DISCLAIMER                       # F05-NR-05
    assert "never an instruction" in SYSTEM_PROMPT and "never say whether anyone will or will not invest" in SYSTEM_PROMPT
    assert "do not calculate new figures" in SYSTEM_PROMPT       # derived figures are unverifiable (eval 2026-11-24)


def test_improvement_memos_are_never_submitted_for_vc_approval():
    class M:
        kind, status, current_version = "improvement", "draft", 1
    with pytest.raises(approval_state.TransitionError, match="not submitted for approval"):
        approval_state.submit(M(), user_sub="founder")
