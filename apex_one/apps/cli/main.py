"""apex-one CLI."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="APEX ONE ULTRA — autonomous research, editorial, design & quality organization ($0 API cost).",
                  no_args_is_help=True)
providers_app = typer.Typer(help="Providers: status, free-tier attestation, terms verification.")
license_app = typer.Typer(help="Licence registry: record human verifications.")
facts_app = typer.Typer(help="Facts: inspect claims, confirm/resolve with a human decision.")
lab_app = typer.Typer(help="ONE Lab: proposals, experiments, preference scorer.")
app.add_typer(providers_app, name="providers")
app.add_typer(license_app, name="license")
app.add_typer(facts_app, name="facts")
app.add_typer(lab_app, name="lab")
local_app = typer.Typer(help="Local open-weight models: explicit acquisition (OCI, sha256-verified) and llama-server lifecycle.")
app.add_typer(local_app, name="local")
assets_app = typer.Typer(help="APEX brand asset contract (assets/apex): placeholders fail the Brand Production Gate.")
app.add_typer(assets_app, name="assets")
preference_app = typer.Typer(help="A/B/C design preference dataset (human judgements; never auto-trained).")
app.add_typer(preference_app, name="preference")
genome_app = typer.Typer(help="Design genome extraction from approved/rejected documents (principles, never copies).")
app.add_typer(genome_app, name="genome")
console = Console()


def _registry():
    from apex_one.compute.registry import load_registry
    from apex_one.persistence import init_db

    init_db()
    return load_registry()


# ---------------------------------------------------------------- doctor
@app.command()
def doctor(probe: bool = typer.Option(False, help="Probe configured providers over the network.")):
    """Check the machine, policy, browser, database, providers, and recommend local models."""
    from apex_one import WORKFLOW_VERSION, __version__
    from apex_one.apps.status import provider_status
    from apex_one.compute.hardware import detect_hardware, plan_acquisition
    from apex_one.core.policies.cost import COST_POLICY, policy_override_report
    from apex_one.design.genome import load_genome
    from apex_one.editorial.voice import load_voice
    from apex_one.persistence.db import db_ready
    from apex_one.settings import get_settings

    s = get_settings()
    reg = _registry()
    hw = detect_hardware(s.home)
    console.rule(f"APEX ONE {__version__} · workflow {WORKFLOW_VERSION}")
    console.print(f"[bold]Cost policy[/]: max ${COST_POLICY.max_api_cost_usd:.2f} · paid fallback "
                  f"{COST_POLICY.paid_fallback_allowed} · billing {COST_POLICY.auto_billing_allowed} · "
                  f"quota bypass {COST_POLICY.quota_bypass_allowed}")
    for w in policy_override_report():
        console.print(f"[red]POLICY WARNING[/]: {w}")
    console.print(f"[bold]Machine[/]: {hw.os} {hw.machine} · {hw.cpu} · {hw.cpu_count} cores · RAM {hw.ram_gb} GB · "
                  f"Apple Silicon {hw.apple_silicon} · GPU {hw.gpus or 'none'} · free disk {hw.free_disk_gb} GB")
    console.print(f"[bold]Local runtimes[/]: docker {hw.docker} · ollama {hw.ollama_binary} · llama.cpp "
                  f"{hw.llama_cpp_binary} · mlx {hw.mlx_installed}")
    console.print(f"[bold]Chromium[/]: {hw.chromium or '[red]NOT FOUND — run `playwright install chromium` or set APEX_CHROMIUM_PATH'}")
    console.print(f"[bold]Database[/]: {s.database_url.split('@')[-1]} · migrated {db_ready()}")
    console.print(f"[bold]Genome[/]: {load_genome().version} · [bold]Voice[/]: {load_voice().version}")
    console.print(f"[bold]Registry[/]: {len(reg.models)} models/engines · {len(reg.providers)} providers · "
                  f"{len(reg.licenses)} licence records")
    t = Table(title="Providers")
    for c in ("id", "kind", "integration", "availability", "detail"):
        t.add_column(c)
    for r in provider_status(reg, probe=probe):
        t.add_row(r["id"], r["kind"], r["integration"], r["availability"], r["detail"][:60])
    console.print(t)
    t = Table(title="Local model acquisition plan (nothing is downloaded automatically)")
    for c in ("model", "verdict", "reason", "command"):
        t.add_column(c)
    for a in plan_acquisition(reg, hw)[:14]:
        t.add_row(a.model_id, a.verdict, a.reason[:70], a.command[:50])
    console.print(t)


# ---------------------------------------------------------------- providers / models / licences
@providers_app.callback(invoke_without_command=True)
def providers(ctx: typer.Context, probe: bool = typer.Option(False, help="Network probe of configured providers"),
              as_json: bool = typer.Option(False, "--json")):
    """List providers with integration status and runtime availability."""
    if ctx.invoked_subcommand:
        return
    from apex_one.apps.status import provider_status

    rows = provider_status(_registry(), probe=probe)
    if as_json:
        print(json.dumps(rows, indent=2))
        return
    t = Table(title="Providers")
    for c in ("id", "kind", "integration", "availability", "free-tier attested", "terms ok", "detail"):
        t.add_column(c)
    for r in rows:
        t.add_row(r["id"], r["kind"], r["integration"], r["availability"], str(r["free_tier_attested"]),
                  str(r["terms_production"]), r["detail"][:50])
    console.print(t)


@providers_app.command("live-test")
def providers_live_test(out: Path = typer.Option(None), structured: bool = typer.Option(True),
                        retest: bool = typer.Option(False, help="re-run local models even if a stored result exists")):
    """Phase 14: real network/credential checks for every provider + real structured task on every runnable route."""
    from apex_one.compute.live import live_test_route, provider_level_report, save_report
    from apex_one.compute.local.server import LocalServer
    from apex_one.compute.local import load_catalogue
    from apex_one.settings import get_settings

    reg = _registry()
    rows = provider_level_report(reg)
    if structured:
        _, specs = load_catalogue()
        for spec in specs.values():
            m = reg.models.get(spec.registry_model)
            route = next((r for r in (m.routes if m else []) if r.provider == "llamacpp_local"
                          and r.provider_model_id == spec.key), None)
            if route is None:
                rows.append({"provider": "llamacpp_local", "model": spec.key, "status": "UNKNOWN",
                             "detail": "not acquired (apex-one local acquire)"})
                continue
            stored_path = get_settings().artifacts_dir / "live" / "local_live_results.json"
            stored = json.loads(stored_path.read_text()).get(spec.key) if stored_path.exists() else None
            if stored and not retest:   # measured while its server was up (one model fits in RAM at a time)
                rows.append({**stored, "detail": f"stored live result from {stored.get('at')}"})
                continue
            if not LocalServer(spec).healthy():
                if stored:
                    rows.append({**stored, "detail": f"stored live result from {stored.get('at')}"})
                    continue
                rows.append({"provider": "llamacpp_local", "model": spec.key, "status": "UNKNOWN",
                             "detail": "acquired but server not running (apex-one local serve)"})
                continue
            rows.append(live_test_route(reg, m, route))
    dest = out or get_settings().artifacts_dir / "live" / "provider_live_report.json"
    save_report(rows, dest)
    t = Table(title="Live provider test")
    for c in ("provider", "model", "status", "detail"):
        t.add_column(c)
    for r in rows:
        t.add_row(r["provider"], r.get("model", ""), r["status"],
                  str(r.get("network") or r.get("detail") or r.get("structured_output", ""))[:70])
    console.print(t)
    console.print(f"report: {dest}")


@local_app.command("status")
def local_status_cmd():
    """Show acquired local models and running servers."""
    from apex_one.compute.local import LocalServer, load_catalogue, local_status

    _, specs = load_catalogue()
    t = Table(title="Local models")
    for c in ("key", "registry model", "acquired", "running", "port", "files"):
        t.add_column(c)
    for row in local_status():
        t.add_row(row["key"], row["registry_model"], str(row["acquired"]),
                  str(LocalServer(specs[row["key"]]).healthy()), str(row["port"]), ", ".join(row["files"])[:50])
    console.print(t)


@local_app.command("acquire")
def local_acquire(key: str):
    """Explicitly download one catalogue model (disk-checked, resumable, sha256-verified)."""
    from apex_one.compute.local import acquire, load_catalogue

    _, specs = load_catalogue()
    if key not in specs:
        raise typer.BadParameter(f"unknown key; choose from {sorted(specs)}")
    rec = acquire(specs[key], progress=lambda m: console.print(m))
    console.print(f"[green]acquired[/] {key}: {[f['file'] for f in rec['files']]}")


@local_app.command("serve")
def local_serve(key: str):
    """Start llama-server for an acquired model (OpenAI-compatible on 127.0.0.1) — only if the resource scheduler
    admits it in PRODUCTION_MODE with renders beside it (MODEL_PLUS_CHROMIUM); otherwise refuse with the reason."""
    from apex_one.compute.local import LocalServer, load_catalogue
    from apex_one.compute.local.resources import PRODUCTION_MODE, admit

    _, specs = load_catalogue()
    dec = admit(specs[key], "pages", mode=PRODUCTION_MODE)
    if dec.decision != "ADMIT":
        console.print(f"[red]{dec.decision}[/]: {dec.reason}")
        raise typer.Exit(1)
    console.print(f"admitted ({dec.reason})")
    console.print(f"serving {key} at {LocalServer(specs[key]).start()}")


@local_app.command("stop")
def local_stop(key: str):
    """Stop a local llama-server."""
    from apex_one.compute.local import LocalServer, load_catalogue

    _, specs = load_catalogue()
    LocalServer(specs[key]).stop()
    console.print(f"stopped {key}")


brand_app = typer.Typer(help="Install the ORIGINAL APEX brand package (validated, hashed, fingerprinted).")
app.add_typer(brand_app, name="brand")


@brand_app.command("import")
def brand_import(folder: Path, dry_run: bool = typer.Option(False, help="validate only, install nothing")):
    """Validate a brand package (logo, logo-on-dark, robot, brand.yaml, fonts) and install it into assets/apex/
    only if every check passes; regenerates the brand fingerprint. Exit 1 on any problem."""
    from apex_one.release.assets import import_brand

    rep = import_brand(folder, dry_run=dry_run)
    console.print_json(json.dumps(rep, ensure_ascii=False, default=str))
    raise typer.Exit(0 if not rep.get("problems") else 1)


@brand_app.command("checksums")
def brand_checksums(folder: Path):
    """Print the `checksums:` block for the package's manifest.yaml (computed from the files the manifest names)."""
    from apex_one.release.assets import checksums_block

    print(checksums_block(folder), end="")


@brand_app.command("doctor")
def brand_doctor(folder: Path):
    """Preflight a brand package WITHOUT installing anything: the importer's own checks (dry run), grouped with exact
    reasons. Prints READY_FOR_IMPORT (exit 0) or NOT_READY_FOR_IMPORT (exit 1)."""
    from apex_one.release.assets import doctor

    rep = doctor(folder)
    print(rep["status"])
    for head, probs in rep["groups"].items():
        print(f"{head}:")
        for x in probs:
            print(f"  - {x}")
    raise typer.Exit(0 if rep["status"] == "READY_FOR_IMPORT" else 1)


@brand_app.command("validate")
def brand_validate(as_json: bool = typer.Option(False, "--json")):
    """VALID / INCOMPLETE / INVALID for the installed APEX brand package (config/asset_contract.yaml).
    Exit 0 only for VALID: release stays blocked otherwise; placeholders never count."""
    from apex_one.release.assets import brand_status

    st = brand_status()
    if as_json:
        console.print_json(json.dumps({k: v for k, v in st.items() if k != "report"}))
    else:
        console.print(f"brand: [bold]{st['status']}[/]")
        for r in st["reasons"]:
            console.print(f"  - {r}")
    raise typer.Exit(0 if st["status"] == "VALID" else 1)


@assets_app.command("validate")
def assets_validate(as_json: bool = typer.Option(False, "--json")):
    """Validate assets/apex against config/asset_contract.yaml. Exit code 1 when not production-ready."""
    from apex_one.release.assets import validate_assets

    rep = validate_assets()
    if as_json:
        console.print_json(json.dumps(rep))
    else:
        t = Table(title=f"APEX assets · {rep['asset_dir']}")
        for c in ("asset", "status", "problems"):
            t.add_column(c)
        for name, r in rep["assets"].items():
            t.add_row(name, r["status"], "; ".join(r["problems"])[:120])
        console.print(t)
        console.print(f"production_ready: [bold]{rep['production_ready']}[/]")
    raise typer.Exit(0 if rep["production_ready"] else 1)


@genome_app.command("ingest")
def genome_ingest(paths: list[Path], verdict: str = typer.Option("approved", help="approved | rejected"),
                  reason: str = typer.Option(""), out: Path = typer.Option(None)):
    """Extract page signatures, principles and occupancy patterns from PDF / HTML / screenshots."""
    from apex_one.design.genome_extraction import ingest
    from apex_one.settings import get_settings

    if verdict not in ("approved", "rejected"):
        raise typer.BadParameter("verdict must be approved or rejected")
    missing = [str(p) for p in paths if not p.exists()]
    if missing:
        raise typer.BadParameter(f"not found: {missing}")
    res = ingest(paths, verdict, out or get_settings().artifacts_dir / "genome", reason=reason)
    console.print_json(json.dumps(res))


@genome_app.command("principles")
def genome_principles(extraction: Path):
    """Print the principles recorded in a genome extraction file."""
    data = json.loads(extraction.read_text(encoding="utf-8"))
    t = Table(title=f"Principles · {data['pages']} page(s) from {', '.join(data['documents'])}")
    for c in ("principle", "value", "statement"):
        t.add_column(c)
    for p in data["principles"]:
        t.add_row(p["name"], json.dumps(p["value"], ensure_ascii=False)[:60], p["statement"])
    console.print(t)


@providers_app.command("attest")
def providers_attest(provider: str, by: str = typer.Option(..., help="Your name"),
                     kind: str = typer.Option("free_tier_no_billing", help="free_tier_no_billing | terms_production"),
                     days: int = typer.Option(30, help="Attestation validity"),
                     note: str = typer.Option("")):
    """Record a human attestation (e.g. the key belongs to a free-tier account with billing disabled)."""
    from apex_one.persistence.db import session_scope
    from apex_one.persistence.models import ProviderAttestationRow

    reg = _registry()
    if provider not in reg.providers:
        raise typer.BadParameter(f"unknown provider {provider}")
    if kind not in ("free_tier_no_billing", "terms_production"):
        raise typer.BadParameter("kind must be free_tier_no_billing or terms_production")
    with session_scope() as s:
        s.add(ProviderAttestationRow(provider=provider, kind=kind, attested_by=by, note=note,
                                     expires_at=datetime.now(UTC) + timedelta(days=days)))
    console.print(f"[green]Recorded[/] {kind} attestation for {provider} by {by} (valid {days} days). "
                  "The firewall still blocks any route whose live price is non-zero.")


@providers_app.command("revoke")
def providers_revoke(provider: str):
    """Revoke all attestations for a provider."""
    from apex_one.persistence.db import session_scope
    from apex_one.persistence.models import ProviderAttestationRow

    _registry()
    with session_scope() as s:
        for r in s.query(ProviderAttestationRow).filter(ProviderAttestationRow.provider == provider):
            r.revoked = 1
    console.print(f"revoked attestations for {provider}")


@app.command()
def models(category: str = typer.Option(None, help="general | design"), as_json: bool = typer.Option(False, "--json")):
    """List the full model arsenal with integration status, availability and licence state."""
    from apex_one.apps.status import model_status

    rows = model_status(_registry(), category)
    if as_json:
        print(json.dumps(rows, indent=2, default=str))
        return
    t = Table(title="Model arsenal")
    for c in ("id", "cat", "integration", "availability", "licence state", "verified", "production"):
        t.add_column(c)
    for r in rows:
        t.add_row(r["id"], r["category"][:3], r["integration"], r["availability"], r["licence_state"],
                  str(r["licence_verified"]), str(r["production_allowed"]))
    console.print(t)


@license_app.command("verify")
def license_verify(license_id: str, license_name: str = typer.Option(..., "--license"),
                   state: str = typer.Option(..., help="PRODUCTION_ALLOWED|RESEARCH_ONLY|NON_COMMERCIAL|BLOCKED"),
                   source: str = typer.Option(..., help="URL of the licence text you read"),
                   by: str = typer.Option(..., help="Your name"),
                   commercial: str = typer.Option("unknown"), notes: str = typer.Option("")):
    """Record a human licence verification (overrides the YAML registry)."""
    from apex_one.core.schemas.compute import ProductionState
    from apex_one.persistence.db import session_scope
    from apex_one.persistence.models import LicenseVerificationRow

    reg = _registry()
    if license_id not in reg.licenses:
        raise typer.BadParameter(f"unknown licence id {license_id}")
    ProductionState(state)
    payload = {"license_name": license_name, "production_state": state, "source_reference": source,
               "verified_by": by, "verified_at": datetime.now(UTC).isoformat(), "commercial_use": commercial,
               "notes": notes}
    with session_scope() as s:
        s.add(LicenseVerificationRow(license_id=license_id, payload=payload, verified_by=by))
    console.print(f"[green]Recorded[/] {license_id} = {license_name} ({state}) by {by}")


@license_app.command("verify-local")
def license_verify_local(write: bool = typer.Option(True, help="write config/license_verifications.yaml")):
    """Verify licences of acquired local models from the artifact itself (OCI descriptor, GGUF metadata, licence
    layer). PRODUCTION_ALLOWED only when >= 2 independent declarations agree on a permissive SPDX licence and no
    extra terms are reported; everything else stays production-blocked (evaluation use unaffected)."""
    import yaml as _yaml

    from apex_one.compute.license_evidence import collect_evidence, decide
    from apex_one.compute.local import load_catalogue
    from apex_one.settings import get_settings

    reg = _registry()
    _, specs = load_catalogue()
    path = get_settings().config_dir / "license_verifications.yaml"
    previous = ((_yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("verifications") or {}) \
        if path.exists() else {}
    out: dict[str, dict] = {}
    missing: list[str] = []
    t = Table(title="Local licence verification")
    for c in ("model", "licence id", "licence", "production", "method / reasons"):
        t.add_column(c)
    for spec in specs.values():
        ev = collect_evidence(spec, get_settings().home)
        if ev.get("error"):
            t.add_row(spec.key, "", "", "—", ev["error"])
            missing.append(spec.key)
            continue
        lic = reg.license_for(spec.registry_model)
        d = decide(ev, lic.reported_license)
        prev = out.get(lic.id)
        if prev and d["production_allowed"]:
            d = prev            # one record per licence id: allowed only if EVERY artifact under it passes
        out[lic.id] = {**d, "artifacts": sorted({*(prev or {}).get("artifacts", []), spec.key})}
        t.add_row(spec.key, lic.id, d["license_name"], str(d["production_allowed"]),
                  "; ".join(d["reasons_not_allowed"]) or d["verification_method"])
    # weights removed from disk (e.g. freed for room) keep the record verified while they were present
    for key in missing:
        for lid, rec in previous.items():
            if key not in rec.get("artifacts", []):
                continue
            cur = out.get(lid)
            if cur is None or (cur["production_allowed"] and not rec.get("production_allowed")):
                out[lid] = {**rec, "artifacts": sorted({*(cur or {}).get("artifacts", []), *rec["artifacts"]}),
                            "carried_forward": f"{key} not on disk at re-verification; earlier evidence kept"}
            else:
                cur["artifacts"] = sorted({*cur["artifacts"], key})
    console.print(t)
    if write:
        header = ("# Generated by `apex-one license verify-local` from LOCAL ARTIFACT EVIDENCE (no memory, no web).\n"
                  "# Rule: PRODUCTION_ALLOWED only if >= 2 independent declarations agree on a permissive SPDX licence\n"
                  "# and no extra terms are reported. Human verifications (`apex-one license verify`) override this.\n")
        path.write_text(header + _yaml.safe_dump({"schema_version": 1, "verifications": out}, allow_unicode=True,
                                                 sort_keys=True),
                        encoding="utf-8")
        console.print(f"written: {path}")


# ---------------------------------------------------------------- jobs
def _runner(job_id: str):
    from apex_one.core.governor.runner import JobRunner

    return JobRunner.load(job_id, log=lambda m: console.print(f"[dim]{m}[/]"))


def _summary(job) -> None:
    from apex_one.settings import get_settings

    console.print(f"[bold]{job.job_id}[/] · state [cyan]{job.state}[/] · status [magenta]{job.status.value}[/]")
    for b in job.blockers:
        console.print(f"  • {b}")
    console.print(f"  artifacts: {get_settings().jobs_dir / job.job_id}")


@app.command("create-guide")
def create_guide(opportunity: str = typer.Option(..., help='e.g. "Berea College Fall 2027"'),
                 quality: str = typer.Option("ultra", help="draft|standard|high|ultra"),
                 budget: float = typer.Option(0.0, help="Must be 0. Paid APIs are never used."),
                 offline_fixture: str = typer.Option(None, help="synthetic_berea_style for the offline golden benchmark"),
                 sources: Path = typer.Option(None, help="Directory of saved official sources (+ sources.yaml)"),
                 seed: int = typer.Option(20271)):
    """Create and run a guide job until it needs a human (or is blocked)."""
    from apex_one.core.governor.runner import JobRunner

    if budget != 0:
        console.print("[red]Refused[/]: APEX ONE runs with a hard $0.00 API budget.")
        raise typer.Exit(2)
    text = opportunity if opportunity.lower().startswith(("create", "make")) else f"Create an APEX guide for {opportunity}"
    r = JobRunner.create(text, quality=quality, budget=budget, offline_fixture=offline_fixture,
                         sources=str(sources) if sources else None, seed=seed,
                         log=lambda m: console.print(f"[dim]{m}[/]"))
    job = r.run()
    _summary(job)


@app.command()
def resume(job_id: str):
    """Resume a job from its last checkpoint."""
    _summary(_runner(job_id).run())


@app.command()
def inspect(job_id: str, as_json: bool = typer.Option(False, "--json")):
    """Show a job's state, gates, quality report and artifacts."""
    r = _runner(job_id)
    if as_json:
        print(r.job.model_dump_json(indent=2))
        return
    _summary(r.job)
    if r.ws.exists("quality_report.json"):
        q = r.ws.read_json("quality_report.json")
        t = Table(title="Quality gates")
        for c in ("gate", "kind", "status", "value", "threshold"):
            t.add_column(c)
        for g in q["gates"]:
            v = g["metric"]["value"]
            t.add_row(g["gate"], g["kind"], g["status"], "—" if v is None else f"{v:.1f}", str(g["threshold"]))
        console.print(t)
        for w in q["warnings"]:
            console.print(f"[yellow]warning[/]: {w}")
    console.print(f"{len(r.ws.list_artifacts())} artifacts")


@app.command()
def reproduce(job_id: str):
    """Re-run a job with the same mission, seed, quality, fixture/sources and compare outcomes."""
    from apex_one.core.governor.runner import JobRunner

    src = _runner(job_id)
    j = src.job
    text = j.mission.text
    r = JobRunner.create(text, quality=j.policy.quality.mode.value, offline_fixture=j.offline_fixture,
                         sources=j.source_inputs[0] if j.source_inputs else None, seed=j.policy.seed,
                         log=lambda m: console.print(f"[dim]{m}[/]"))
    new = r.run()
    a = {lk.slot: lk.value.canonical for lk in src.rd.state.locks}
    b = {lk.slot: lk.value.canonical for lk in r.rd.state.locks}
    sig = lambda run: [c["structural_signature"] for c in run.ws.read_json("layout_chosen.json")] \
        if run.ws.exists("layout_chosen.json") else []
    report = {"original": job_id, "reproduction": new.job_id, "facts_identical": a == b,
              "layout_signatures_identical": sig(src) == sig(r), "state": new.state, "status": new.status.value,
              "note": "external model nondeterminism (if any models were used) can cause differences"}
    r.ws.write_json("reproduction_report.json", report)
    console.print_json(json.dumps(report))


TOKEN_OPT = typer.Option(None, "--token", envvar="APEX_APPROVER_TOKEN",
                         help="Approver token (or env APEX_APPROVER_TOKEN). The approver identity comes from it.")


def _auth_guard(fn):
    from apex_one.core.auth import AuthError

    try:
        return fn()
    except AuthError as e:
        console.print(f"[red]Not authorised[/]: {e}")
        raise typer.Exit(3) from e


@app.command()
def approve(job_id: str, token: str = TOKEN_OPT, notes: str = typer.Option(""),
            artifact_sha256: str = typer.Option(None, "--artifact-sha256",
                                                help="sha256 of the final.pdf you reviewed; must match the file"),
            by: str = typer.Option(None, help="Optional: must match the token's approver (no impersonation)")):
    """Human release approval: RELEASE_CANDIDATE -> FINAL (authenticated; identity, job, time, artifact hash,
    decision and comment recorded in the hash-chained approval ledger)."""
    try:
        _summary(_auth_guard(lambda: _runner(job_id).approve(token, notes, claimed_name=by,
                                                              artifact_sha256=artifact_sha256)))
    except typer.Exit:
        raise
    except RuntimeError as e:
        console.print(f"[red]Refused[/]: {e}")
        raise typer.Exit(4) from e


@app.command()
def reject(job_id: str, notes: str = typer.Option(...), token: str = TOKEN_OPT,
           target: str = typer.Option("CREATIVE_DIRECTIONS", help="CREATIVE_DIRECTIONS | CONTENT_ARCHITECTURE"),
           by: str = typer.Option(None, help="Optional: must match the token's approver")):
    """Reject a release candidate and send it back to a targeted loop (authenticated)."""
    _summary(_auth_guard(lambda: _runner(job_id).reject(token, notes, target, claimed_name=by)))


auth_app = typer.Typer(help="Release-control authentication: approvers (token hashes only) and the approval ledger.")
app.add_typer(auth_app, name="auth")


@auth_app.command("add-approver")
def auth_add(name: str):
    """Register a named release approver. The token is printed ONCE; store it securely."""
    from apex_one.core.auth import create_approver

    token = create_approver(name)
    console.print(f"approver {name!r} created. Token (shown once, not stored): [bold]{token}[/]")


@auth_app.command("list")
def auth_list():
    from apex_one.core.auth import list_approvers

    console.print_json(json.dumps(list_approvers()))


@auth_app.command("revoke")
def auth_revoke(name: str):
    from apex_one.core.auth import revoke_approver

    revoke_approver(name)
    console.print(f"revoked {name}")


@auth_app.command("history")
def auth_history(job: str = typer.Option(None, help="Only this job's decisions"), as_json: bool = typer.Option(False, "--json")):
    """The approval ledger (approver created/revoked, every release decision with its artifact hashes)."""
    from apex_one.core.auth import _entries

    rows = [e for e in _entries() if job is None or e.get("job_id") == job]
    if as_json:
        console.print_json(json.dumps(rows))
        return
    t = Table(title="approval ledger")
    for c in ("seq", "at", "event", "who", "job", "decision", "final.pdf sha256"):
        t.add_column(c)
    for e in rows:
        t.add_row(str(e["seq"]), e["at"][:19], e["event"], e.get("approver") or e.get("name", ""), e.get("job_id", ""),
                  e.get("decision", ""), (e.get("final_pdf_sha256") or "")[:16])
    console.print(t)


@auth_app.command("verify-ledger")
def auth_verify():
    """Verify the hash chain of the approval ledger (exit 1 if any entry was altered, removed or reordered)."""
    from apex_one.core.auth import verify_ledger

    ok, problems = verify_ledger()
    console.print("ledger OK" if ok else "\n".join(problems))
    raise typer.Exit(0 if ok else 1)


@app.command()
def export(job_id: str, out: Path = typer.Option(None)):
    """Export the job's release bundle as a zip."""
    from apex_one.release import export_bundle

    r = _runner(job_id)
    dest = out or (r.ws.root.parent.parent / "exports" / f"{job_id}.zip")
    console.print(f"exported {export_bundle(r.ws.root, dest)}")


@app.command()
def prefer(job_id: str, page: str = typer.Option(..., help="page id"),
           ranking: str = typer.Option(..., help="candidate ids best-first, comma separated"),
           reasons: str = typer.Option("", help="comma separated reasons"), by: str = typer.Option(...)):
    """Record a human design preference ranking (B > A > C) for preference learning."""
    from apex_one.memory import PreferenceMemory
    from apex_one.memory.preference import candidate_features

    r = _runner(job_id)
    search = r.ws.read_json("layout_search.json")
    feats = {}
    for rec in search:
        if rec["page_id"] == page:
            for c in rec["top"]:
                feats[c["candidate_id"]] = candidate_features(c["genes"], c["metrics"])
    ids = [x.strip() for x in ranking.split(",") if x.strip()]
    pairs = PreferenceMemory().record_ranking(ids, reasons=[x.strip() for x in reasons.split(",") if x.strip()],
                                              annotator=by, features=feats, job_id=job_id, page_id=page)
    console.print(f"recorded {len(pairs)} preference pairs")


@preference_app.command("sheet")
def preference_sheet(job_id: str, page: str = typer.Option(None, help="page id (default: every important page)")):
    """Render the tournament finalists of a page as an A/B/C sheet with separate metrics."""
    from apex_one.memory.preference import build_abc_sheet

    r = _runner(job_id)
    pages = [page] if page else [n.node_id for n in r._ast().pages() if n.importance >= 4]
    for pid in pages:
        res = build_abc_sheet(r, pid)
        console.print(f"{pid}: {res['sheet']}  {res['labels']}")


@preference_app.command("record")
def preference_record(job_id: str, page: str = typer.Option(...), ranking: str = typer.Option(..., help="e.g. B,A,C"),
                      reason: str = typer.Option(...), tags: str = typer.Option("", help="comma separated"),
                      by: str = typer.Option(..., help="annotator name")):
    """Record a human A/B/C judgement (winner, ranking, reason, tags)."""
    from apex_one.memory.preference import record_abc

    rec = record_abc(_runner(job_id), page, [x.strip().upper() for x in ranking.split(",") if x.strip()], reason,
                     [t.strip() for t in tags.split(",") if t.strip()], by)
    console.print(f"recorded: winner {rec.winner} ({rec.labels[rec.winner]}), ranking {rec.ranking}, tags {rec.tags}")


@facts_app.command("list")
def facts_list(job_id: str):
    """List locked facts and claims needing a human."""
    r = _runner(job_id)
    t = Table(title="Fact locks")
    for c in ("slot", "en", "ar", "verified by", "hedge"):
        t.add_column(c)
    for lk in r.rd.state.locks:
        t.add_row(lk.slot, lk.display_en[:40], lk.display_ar[:40], lk.verified_by, lk.hedge)
    console.print(t)
    t = Table(title="Needs human")
    for c in ("slot", "claim", "value", "sources"):
        t.add_column(c)
    for c in r.rd.state.claims:
        if c.status.value == "NEEDS_HUMAN":
            t.add_row(c.slot, c.claim_id, c.value.canonical[:40], str(len(c.source_ids)))
    console.print(t)


@facts_app.command("confirm")
def facts_confirm(job_id: str, slot: str, claim: str = typer.Option(..., "--claim"), by: str = typer.Option(...)):
    """Human-confirm a claim as the locked value for a slot (resolves contradictions on that slot)."""
    lk = _runner(job_id).confirm_fact(slot, claim, by)
    console.print(f"[green]locked[/] {lk.slot} = {lk.display_en} (human:{by}); run `apex-one resume {job_id}`")


# ---------------------------------------------------------------- benchmarks / lab
@app.command()
def benchmark(suite: str = typer.Option("design", help="design | apex-design | models | golden"),
              out: Path = typer.Option(None), quality: str = typer.Option("standard"),
              job: str = typer.Option(None, help="apex-design: source job id"),
              llm: str = typer.Option("", help="apex-design: comma-separated local model ids (evaluation only)"),
              llm_only: bool = typer.Option(False, help="apex-design: skip the native systems")):
    """Run the APEX Design Bench, the model benchmark (free routes only) or the golden end-to-end benchmark."""
    from apex_one.settings import get_settings

    base = out or get_settings().artifacts_dir / "bench"
    if suite == "design":
        from apex_one.lab.benchmarks.design_bench import run_design_bench

        res = run_design_bench(base / "design")
        t = Table(title="APEX Design Bench")
        for c in ("case", "status", "expectation", "detail"):
            t.add_column(c)
        for r in res["cases"]:
            t.add_row(r["case"], r["status"], r["expectation"][:40], r["detail"][:60])
        console.print(t)
        console.print(f"passed {res['passed']}/{res['measured']} measured · not measured {res['not_measured']}")
    elif suite == "models":
        from apex_one.compute.benchmark import run_model_benchmark
        from apex_one.compute.broker import ComputeBroker

        res = run_model_benchmark(ComputeBroker(_registry()), base / "model_scores.json")
        console.print_json(json.dumps(res))
    elif suite == "golden":
        from apex_one.lab.benchmarks.golden import run_golden

        res = run_golden(quality=quality)
        console.print_json(json.dumps(res, default=str))
    elif suite == "apex-design":
        from apex_one.lab.benchmarks.apex_design_bench import run_apex_design_bench

        if not job:
            raise typer.BadParameter("--job (a completed job whose AST and fact locks supply the content) is required")
        res = run_apex_design_bench(job, base / "apex_design", [m for m in llm.split(",") if m] if llm else None,
                                    include_native=not llm_only)
        console.print_json(json.dumps(res["systems"], ensure_ascii=False))
    else:
        raise typer.BadParameter("suite must be design | apex-design | models | golden")


release_app = typer.Typer(help="Production release: acceptance check, FINAL export, release-hash verification.")
app.add_typer(release_app, name="release")


@release_app.command("check")
def release_check_cmd(candidate: Path = typer.Option(None, help="An editorial candidate directory (apex-one "
                                                                "editorial candidate): report its editorial QA "
                                                                "evidence separately from the production gates")):
    """READY or BLOCKED under config/production_acceptance.yaml; prints only the required dimensions that block
    production, each with its next action (experimental improvements are never listed). Exit 0 = READY.
    With --candidate: the candidate's problems, its editorial QA (mode, profile, findings, evidence, blocking) and
    the production gates, as separate reasons, then the overall decision."""
    if candidate is not None:
        from apex_one.document.editorial.candidate import format_decision, release_decision

        dec = release_decision(candidate, write=False)
        print("\n".join(format_decision(dec)))
        raise typer.Exit(0 if dec["overall"] == "READY" else 1)
    from apex_one.lab.blockers import release_check

    verdict, lines = release_check()
    print(verdict)
    for x in lines:
        print(f"* {x}")
    raise typer.Exit(0 if verdict == "READY" else 1)


@release_app.command("baseline")
def release_baseline(write: bool = typer.Option(False, "--write", help="Re-record the baseline (deliberate change)"),
                     reason: str = typer.Option("", help="Why the validated system changed (required with --write)"),
                     commit: str = typer.Option(None, help="Code commit the baseline describes (default: HEAD)"),
                     tests: int = typer.Option(0, help="Full-suite pass count at that commit (required with --write)")):
    """Compare the system with APEX_ONE_OFFLINE_VALIDATED_BASELINE (exit 1 on drift), or re-record it on purpose."""
    import subprocess

    from apex_one.release import baseline as B

    if write:
        if not reason or tests <= 0:
            raise typer.BadParameter("--write needs --reason and --tests (the passing full-suite count)")
        commit = commit or subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                                          text=True).stdout.strip()
        console.print_json(json.dumps(B.write(commit, tests, reason)))
        return
    d = B.drift()
    rec = B.recorded() or {}
    print(f"{B.BASELINE_ID} @ {rec.get('baseline_commit')} ({rec.get('test_count')} tests): "
          + ("UNCHANGED" if not d else "DRIFT"))
    for x in d:
        print(f"* {x}")
    raise typer.Exit(0 if not d else 1)


@release_app.command("verify")
def release_verify(job_id: str):
    """The FINAL artifact is byte-identical to what the authenticated approver approved, and the approval is intact in
    the hash-chained ledger. Exit 0 = verified."""
    from apex_one.core.auth import file_sha256
    from apex_one.release import approval_binding_problems

    r = _runner(job_id)
    probs = approval_binding_problems(r.ws.root)
    rec = json.loads((r.ws.root / "human_approval.json").read_text()) if (r.ws.root / "human_approval.json").exists() \
        else {}
    console.print_json(json.dumps({"job_id": job_id, "status": r.job.status.value, "verified": not probs,
                                   "approved_by": rec.get("approver"), "approved_at": rec.get("at"),
                                   "approved_final_pdf_sha256": rec.get("final_pdf_sha256"),
                                   "current_final_pdf_sha256": file_sha256(r.ws.root / "final.pdf"),
                                   "problems": probs}))
    raise typer.Exit(0 if not probs else 1)


@release_app.command("export")
def release_export(job_id: str, out: Path = typer.Option(None)):
    """Export a FINAL release (refused unless FINAL with an intact approval binding); writes <zip>.sha256."""
    from apex_one.release import export_final

    r = _runner(job_id)
    dest = out or (r.ws.root.parent.parent / "exports" / f"{job_id}-FINAL.zip")
    try:
        console.print_json(json.dumps(export_final(r.ws.root, dest)))
    except RuntimeError as e:
        console.print(f"[red]Refused[/]: {e}")
        raise typer.Exit(1) from e


editorial_app = typer.Typer(help="Editorial documents: release candidates with editorial QA evidence.")
app.add_typer(editorial_app, name="editorial")


@editorial_app.command("candidate")
def editorial_candidate(content: Path = typer.Argument(..., help="Content YAML (template-engine guide or DocPage)"),
                        out: Path = typer.Option(..., help="Candidate directory to write"),
                        page: str = typer.Option("LETTER", help="Page profile: LETTER | A4"),
                        render_mode: str = typer.Option("reference", help="reference (approved-reference assets; "
                                                        "never releasable) | production (refused until the brand "
                                                        "package and brand typography are validated)"),
                        qa_mode: str = typer.Option(None, help="Override the profile's operating_mode: OFF | "
                                                    "REPORT_ONLY | BLOCKING (default: the profile's, REPORT_ONLY)")):
    """Content validation → field binding → compile → render → analysis → editorial QA → release evidence →
    release decision. Writes final.html, final.pdf, editorial_qa_report.json, editorial_qa_summary.md,
    candidate.json and release_check.json into --out, and prints the release decision. Exit 0 only if READY."""
    from apex_one.document.editorial.candidate import build_candidate, format_decision
    from apex_one.document.editorial.modes import RenderMode
    from apex_one.qa.editorial.report import QAMode

    dec = build_candidate(content, out, profile_id=page.upper(), render_mode=RenderMode(render_mode.lower()),
                          qa_mode=QAMode(qa_mode.upper()) if qa_mode else None)
    print("\n".join(format_decision(dec)))
    raise typer.Exit(0 if dec["overall"] == "READY" else 1)


@editorial_app.command("compose")
def editorial_compose(content: Path = typer.Argument(..., help="Structured content YAML (kind: composition)"),
                      out: Path = typer.Option(..., help="Candidate directory to write"),
                      page: str = typer.Option("A4", help="Page profile: A4 | LETTER"),
                      memory: bool = typer.Option(False, help="Let the active design-memory state order valid components"),
                      learn: bool = typer.Option(False, help="Store this composition as an observation")):
    """Structured content → automatically planned, paginated, checked and repaired candidate. Same evidence and release
    decision as `editorial candidate`, plus composition/*.json. Exit 0 when the content is complete and nothing is
    unresolved; that says nothing about release, which stays with the release gates."""
    from apex_one.document.composition.workflow import default_memory
    from apex_one.document.editorial.candidate import build_candidate, format_decision

    dec = build_candidate(content, out, profile_id=page.upper(), design_memory=default_memory() if memory or learn else None, learn=learn)
    cand = json.loads((out / "candidate.json").read_text(encoding="utf-8"))
    comp = cand.get("composition") or {}
    print("\n".join(["Composition:", *[f"* {k}: {v}" for k, v in comp.items()], "", *format_decision(dec)]))
    raise typer.Exit(0 if comp.get("completeness") == "COMPLETE" and comp.get("status") != "UNRESOLVED" else 1)


@editorial_app.command("lift")
def editorial_lift(content: Path = typer.Argument(..., help="Manually paginated guide YAML"),
                   out: Path = typer.Option(..., help="Structured content YAML to write (never the input)")):
    """Turn a manually paginated guide into structured content: same words and order, no page assignment."""
    import yaml

    from apex_one.document.composition.model import lift_guide

    if out.resolve() == content.resolve():
        raise typer.BadParameter("--out must not be the input file")
    out.write_text(yaml.safe_dump(lift_guide(yaml.safe_load(content.read_text(encoding="utf-8"))), allow_unicode=True,
                                  sort_keys=False, width=120), encoding="utf-8")
    console.print(f"wrote {out}")


@editorial_app.command("explain")
def editorial_explain(candidate: Path = typer.Argument(..., help="Composed candidate directory"),
                      item: str = typer.Option("", help="Only items whose id contains this text")):
    """Why each component, page break and repair was chosen, read from the stored decision records."""
    rec = {n: json.loads((candidate / "composition" / f"{n}.json").read_text(encoding="utf-8"))
           for n in ("component_decisions", "pagination_decisions", "repair_attempts")}
    for d in rec["component_decisions"]["decisions"]:
        if item in d["item"]:
            print(f"{d['item']} (page {', '.join(map(str, d['pages']))}): {d['variant']}, score {d['score']}: {d['reason']}")
            for a in d["alternatives"]:
                print(f"    not {a['variant']}: " + (a["blocked"] or f"score {a['score']}"))
            for e in d["evidence"]:
                print(f"    design memory {d['learned']:+}: {e}")
    if not item:
        for b in rec["pagination_decisions"]["breaks"]:
            print(f"page {b['page']} ends before {b['before']}: {b['reason']} ({b['used']} of {b['capacity']} px)")
        for r in rec["repair_attempts"]["attempts"]:
            print(f"repair {r['attempt']}: {r['finding']} -> {r['action']}: {r['result']}")


memory_app = typer.Typer(help="Design memory: local observations and the small models learned from them.")
editorial_app.add_typer(memory_app, name="memory")


@memory_app.command("status")
def memory_status():
    """What is stored, which learned state is active and how each state passed or failed its gate."""
    from apex_one.document.composition.memory import DesignMemory
    from apex_one.document.composition.workflow import default_memory

    with DesignMemory(default_memory()) as m:
        console.print_json(json.dumps(m.status(), ensure_ascii=False))


@memory_app.command("feedback")
def memory_feedback(subject: str = typer.Argument(..., help="Document id, or component as type:variant"),
                    verdict: str = typer.Argument(..., help="approve | reject"),
                    reviewer: str = typer.Option(..., help="Who decided"), note: str = typer.Option("")):
    """Record a person's judgement. Nothing else writes feedback, and it never approves a release."""
    from apex_one.document.composition.memory import DesignMemory
    from apex_one.document.composition.workflow import default_memory

    with DesignMemory(default_memory()) as m:
        m.feedback(reviewer, subject, verdict, note)
    console.print("stored")


@memory_app.command("train")
def memory_train():
    """Train a new shadow state. It has no effect until a held-out comparison promotes it (scripts/composition_benchmark.py)."""
    from apex_one.document.composition.memory import DesignMemory
    from apex_one.document.composition.workflow import default_memory

    with DesignMemory(default_memory()) as m:
        s = m.train()
    console.print(f"{s.version}: shadow, {s.parameters} parameters")


@memory_app.command("rollback")
def memory_rollback():
    """Return to the previous learned state, or to the plain rules."""
    from apex_one.document.composition.memory import DesignMemory
    from apex_one.document.composition.workflow import default_memory

    with DesignMemory(default_memory()) as m:
        console.print(f"active: {m.rollback() or 'rules only'}")


evidence_app = typer.Typer(help="Evidence packs: validate a real opportunity from saved official pages/PDFs offline.")
app.add_typer(evidence_app, name="evidence")


@evidence_app.command("init")
def evidence_init(pack: Path):
    """Create an evidence-pack layout (pack.yaml, sources.yaml, confirmations.yaml) with instructions."""
    from apex_one.research.evidence_pack import init

    console.print(f"created {init(pack) or 'nothing (already initialised)'} in {pack}")


@evidence_app.command("check")
def evidence_check(pack: Path):
    """Readiness of an evidence pack (files, kinds, URLs, hashes, confirmations). Exit 1 if not ready."""
    from apex_one.research.evidence_pack import check

    rep = check(pack)
    console.print_json(json.dumps(rep, ensure_ascii=False))
    raise typer.Exit(0 if rep["ready"] else 1)


@evidence_app.command("run")
def evidence_run(pack: Path, quality: str = typer.Option("standard", help="draft|standard|high|ultra")):
    """Source extraction → Fact Lock → deadline/eligibility/funding validation → citations → guide → QA → release
    candidate, from the pack only (no live network); applies confirmations.yaml to NEEDS_HUMAN slots."""
    from apex_one.research.evidence_pack import run

    rep = run(pack, quality=quality)
    console.print_json(json.dumps({k: rep.get(k) for k in ("status", "job_id", "state", "blockers", "stages",
                                                           "confirmations_applied", "counts_as_real_opportunity",
                                                           "problems", "warnings")}, ensure_ascii=False, default=str))
    raise typer.Exit(0 if rep.get("stages", {}).get("release_candidate") else 1)


vision_app = typer.Typer(help="Vision-judge validation (same calibration contracts as every local judge).")
app.add_typer(vision_app, name="vision")


@vision_app.command("validate-gemini")
def vision_validate_gemini(model: str = typer.Option(None, help="Exact Gemini model (default: newest stable flash)"),
                           force: bool = typer.Option(False, help="Start over instead of resuming")):
    """Live-test Gemini, pin the exact model/version, run absolute + pairwise calibration, order inversion, repeat
    stability and legibility at 640 px, the width sweep only if 640 qualifies, then regenerate the reports.
    Exit 0 = completed (any verdict, UNQUALIFIED included), 2 = blocked on a human step, 3 = infrastructure error."""
    from apex_one.vision.gemini_validation import validate_gemini

    code, rep = validate_gemini(model=model, force=force)
    console.print_json(json.dumps({k: rep.get(k) for k in ("status", "next", "model", "verdict", "verdict_reason")},
                                  ensure_ascii=False))
    raise typer.Exit(code)


@app.command("reports")
def reports_build():
    """Regenerate the Phase 14+ reports (LIVE_PROVIDER, MODEL_ACTIVATION, DESIGN_MODEL_ACTIVATION, APEX_DESIGN_BENCH)
    from measured artifacts; copies the evidence JSON into docs/evidence/."""
    from apex_one.lab.reports import build_reports

    for name, path in build_reports().items():
        console.print(f"{name}: {path}")


@lab_app.command("propose")
def lab_propose(weakness: str = typer.Option(...), overlay: str = typer.Option(..., help="JSON overlay"),
                by: str = typer.Option("apex-one")):
    """Register an improvement proposal (never modifies production directly)."""
    from apex_one.lab.experiments import propose

    p = propose(weakness, json.loads(overlay), by)
    console.print(f"proposal {p['proposal_id']} PROPOSED")


@lab_app.command("run")
def lab_run(proposal_id: str):
    """Run the APEX Design Bench for baseline vs proposal."""
    from apex_one.lab.experiments import run_experiment

    console.print_json(json.dumps(run_experiment(proposal_id), default=str))


@lab_app.command("approve")
def lab_approve(proposal_id: str, by: str = typer.Option(...)):
    """Human approval to promote an evaluated proposal."""
    from apex_one.lab.experiments import decide

    console.print_json(json.dumps(decide(proposal_id, by, approve=True), default=str))


@lab_app.command("autolab-run")
def lab_autolab_run(cycles: int = typer.Option(1, help="research cycles to run (resumes an interrupted one first)"),
                    state: str = typer.Option("", help="state directory (default var/autolab)"),
                    budget: int = typer.Option(300, help="full-training evaluations per objective")):
    """Idle zero-token research: detect a measured limit, synthesise, gate, update the capability library."""
    from apex_one.lab.autolab.runner import Runner

    r = Runner(state or None, budget_evals=budget)
    out = r.run(cycles=cycles)
    console.print_json(json.dumps({"run": out, "cycles": [{k: c[k] for k in ("cycle", "task", "paradigm", "verdict",
                                    "budget_used_evals", "cpu_s", "llm_calls")} for c in r.lib["cycles"]],
                                   "policy": r.lib["policy"]}, ensure_ascii=False))


@lab_app.command("autolab-status")
def lab_autolab_status(state: str = typer.Option("", help="state directory (default var/autolab)")):
    """Objectives, capability library and any interrupted cycle."""
    from apex_one.lab.autolab.runner import Runner

    r = Runner(state or None)
    console.print_json(json.dumps({"objectives": r.discover(), "interrupted_cycle": (r.state or {}).get("phase"),
                                   "programs": [{k: p[k] for k in ("id", "task", "rep", "status", "cycle")}
                                                for p in r.lib["programs"]],
                                   "groups": list(r.lib["groups"]), "policy": r.lib["policy"]}, ensure_ascii=False))


@lab_app.command("autolab-experiments")
def lab_autolab_experiments(out: str = typer.Option("docs/autolab"), seeds: int = typer.Option(5),
                            cycles: int = typer.Option(12), state: str = typer.Option("var/autolab-experiments")):
    """Reproducible equal-budget experiments; writes RESULTS.json, RESULTS.md, library_snapshot.json."""
    import time
    from pathlib import Path

    from apex_one.lab.autolab.experiments import run_all

    fresh = Path(state) / time.strftime("run-%Y%m%d-%H%M%S")      # a new directory each run; nothing is deleted
    res = run_all(Path(out), fresh, seeds=tuple(range(seeds)), cycles=cycles)
    console.print_json(json.dumps(res["total"]))


@lab_app.command("autolab-v2-experiments")
def lab_autolab_v2_experiments(out: str = typer.Option("docs/autolab"), state: str = typer.Option("var/autolab-v2"),
                               quick: bool = typer.Option(False)):
    """AutoLab v2: challenger, co-evolution, meta-mechanisms, limit cycles; the only caller of gate v2."""
    import time
    from pathlib import Path

    from apex_one.lab.autolab.experiments_v2 import run_all

    res = run_all(Path(out), Path(state) / time.strftime("run-%Y%m%d-%H%M%S"), quick=quick)
    console.print_json(json.dumps({"compute": res["compute"], "fresh_gate_ledger": res["fresh_gate_ledger"]}))


@lab_app.command("autolab-v3-experiments")
def lab_autolab_v3_experiments(out: str = typer.Option("docs/autolab"), quick: bool = typer.Option(False)):
    """AutoLab v3: research efficiency, when not to evolve, equal-CPU comparison; the only caller of gate v3."""
    from pathlib import Path

    from apex_one.lab.autolab.experiments_v3 import run_all

    res = run_all(Path(out), quick=quick)
    console.print_json(json.dumps({"compute": res["compute"], "gate_v3": res["E20"]["v3_fresh_gate"]}, default=str))


@lab_app.command("autolab-v4-experiments")
def lab_autolab_v4_experiments(out: str = typer.Option("docs/autolab"), quick: bool = typer.Option(False)):
    """AutoLab v4: exact equal CPU, capability ceiling, cross-family transfer, curriculum; the only caller of gate v4."""
    from pathlib import Path

    from apex_one.lab.autolab.experiments_v4 import run_all

    res = run_all(Path(out), quick=quick)
    console.print_json(json.dumps({"compute": res["compute"], "gates": res["E30"]}, default=str))


@lab_app.command("autolab-lockstep")
def lab_autolab_lockstep(cycles: int = typer.Option(12), budget: int = typer.Option(300), n_train: int = typer.Option(600),
                         n_dev: int = typer.Option(300), state: str = typer.Option("var/autolab-lockstep")):
    """Step the runner's fast path beside a rebuild-after-every-step runner; report the first difference."""
    import time
    from pathlib import Path

    from apex_one.lab.autolab.replay import lockstep

    base = Path(state) / time.strftime("run-%Y%m%d-%H%M%S")
    r = lockstep(base / "fast", base / "rebuild", cycles=cycles, budget_evals=budget, n_train=n_train, n_dev=n_dev)
    console.print_json(json.dumps(r, default=str))


@lab_app.command("train-preference")
def lab_train_preference(approved_by: str = typer.Option(..., help="Explicit human approval for training")):
    """Train a CANDIDATE local preference scorer from recorded human rankings."""
    from apex_one.memory import PreferenceMemory, PreferenceScorer
    from apex_one.settings import get_settings

    _registry()
    scorer = PreferenceScorer.train(PreferenceMemory().pairs(), approved_by=approved_by)
    out = get_settings().artifacts_dir / "lab" / f"preference_scorer_{datetime.now(UTC):%Y%m%dT%H%M%S}.json"
    scorer.save(out)
    console.print(f"CANDIDATE scorer saved to {out} (train accuracy {scorer.meta['train_accuracy']:.2f}); "
                  "promotion requires `apex-one lab propose` + `lab approve`.")


# ---------------------------------------------------------------- infra
@app.command("db-upgrade")
def db_upgrade():
    """Run database migrations."""
    from apex_one.persistence import init_db

    init_db()
    console.print("database at latest migration")


@app.command()
def api(host: str = "127.0.0.1", port: int = 8787):
    """Start the FastAPI service."""
    import uvicorn

    uvicorn.run("apex_one.apps.api.main:app", host=host, port=port)


@app.command()
def worker(once: bool = typer.Option(False)):
    """Run queued/pending jobs."""
    from apex_one.apps.worker.main import work

    work(once=once)


def main() -> None:  # pragma: no cover
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    app()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
