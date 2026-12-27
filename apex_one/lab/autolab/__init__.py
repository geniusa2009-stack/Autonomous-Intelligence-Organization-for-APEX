"""APEX Autolab: zero-token research on one measured APEX weakness.

The weakness: the production rule extractor (`apex_one.research.evidence.extractor.RuleEvidenceExtractor`)
picks the FIRST date of a sentence that contains a deadline cue, so "Applications open Jan 5 and close Mar 1"
yields Jan 5. The lab detects that limit from measurements, searches for structurally different selection
programs, validates them on protected cases it never sees during search, and keeps what it learns in a
capability library that later research cycles reuse.

Zero-token by construction: symbolic programs, statistics and search only. No hosted or local model is
called, no generated code is executed (programs are JSON data run by a fixed interpreter), nothing is
trained. The lab never modifies production code or configuration; a validated program is a proposal for a
human (see docs/autolab/AUTOLAB_REPORT.md).
"""
