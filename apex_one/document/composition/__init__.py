"""Intelligent composition: structured, verified content → a paginated editorial document.

    source → semantic items with stable atom ids (model) → component decisions (planner) → measured heights (measure)
    → page breaks (paginate) → ordinary guide pages, compiled and rendered by the existing editorial path
    → completeness, visual integrity and balance → bounded repair (engine)

The output of the planner is a normal template-engine guide document, so the compiler, renderer, QA and evidence
guards of `apex_one.document.editorial` / `apex_one.qa.editorial` are used as they are. Nothing here runs for an existing
guide, DocPage or reference: the mode is chosen by the content itself (`kind: composition`)."""
