#!/usr/bin/env python3
"""Re-derive the site's factual claims from the sibling repositories.

Every claim below was wrong on the live site at some point, or is one sentence
away from becoming wrong. The audit that found them was a one-off; this is the
part that runs again.

Same idea as construct-messenger/scripts/check_privacy_manifest.sh: a document
maintained by hand drifts, so derive it instead of re-reading it.

    python3 scripts/check-claims.py          # exit 1 on any failure
    python3 scripts/check-claims.py -v       # show every check

NOT a test of the code — it does not care whether the code is *right*, only
whether the website still describes it accurately.
"""
from __future__ import annotations

import datetime
import html
import json
import pathlib
import re
import sys

HOME = pathlib.Path.home() / "Code"
SITE = pathlib.Path(__file__).resolve().parent.parent

IOS = HOME / "construct-messenger"
CORE = HOME / "construct-core"
SERVER = HOME / "construct-server"

VERBOSE = "-v" in sys.argv
failures: list[str] = []
skipped: list[str] = []
executed = 0


def read(path: pathlib.Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def site_copy() -> str:
    """Every published string, in every locale, plus the pages themselves.

    This read en.json alone for its first month, which made it a checker for the
    *translation*. Russian is the language the copy is written in — the English
    and Japanese are derived from it — so scanning only English inspected the
    downstream copy and trusted the source. A claim corrected in en.json while
    ru.json kept the old sentence passed green, and a claim only ever made in
    Russian was never read at all.

    Locale values are joined with a newline, not a space: a sentence ending one
    string and a sentence starting the next must not fuse into a phrase that
    matches a pattern neither of them contains.
    """
    parts = []
    for lang in ("en", "ru", "ja", "hy", "fr", "uk", "tr"):
        raw = read(SITE / f"i18n/{lang}.json")
        if raw:
            parts.append("\n".join(json.loads(raw).values()))
    # add.html and contact.html carry their copy inline rather than through the
    # locale files, so nothing here saw them until they were named. They make
    # the same claims about invites — single use, twelve hours — that the FAQ
    # makes, and a claim is no less published for being on a page you reach only
    # by following a link.
    # technical.html carries the post-quantum copy (features, how it works, why) and was not
    # read until 2026-10-01, so a stale claim there passed every run.
    for page in ("index.html", "faq.html", "privacy.html", "crypto.html",
                 "add.html", "contact.html", "technical.html", "terms.html", "support.html",
                 "roadmap.html", "compare.html"):
        t = read(SITE / page)
        if t:
            parts.append(t)
    return "\n".join(parts)


def check(name: str, ok: bool | None, detail: str) -> None:
    global executed
    if ok is None:
        skipped.append(f"SKIP {name}: {detail}")
        return
    executed += 1
    if ok:
        if VERBOSE:
            print(f"  ok   {name}")
        return
    failures.append(f"FAIL {name}\n       {detail}")


def repo_claim(name: str, repo: pathlib.Path, rel: str, pattern: str,
               present: bool, detail: str) -> None:
    """Assert `pattern` is (or is not) in a sibling repo file."""
    if not repo.exists():
        check(name, None, f"{repo.name} not checked out")
        return
    text = read(repo / rel)
    if text is None:
        check(name, False, f"{rel} is gone — the claim's evidence moved. {detail}")
        return
    found = re.search(pattern, text) is not None
    check(name, found is present, detail)


COPY = site_copy()


def copy_says(pattern: str) -> bool:
    return re.search(pattern, COPY, re.IGNORECASE) is not None


print("check-claims: re-deriving site claims from the code\n")

# ── Post-quantum ─────────────────────────────────────────────────────────────
#
# The site says PQXDH. What makes that true is the initiator encapsulating to
# the peer's Kyber prekey at session init — NOT the negotiated suite id. Reading
# the suite is what produced a wrong retraction on 2026-08-12: PQXDH is not
# suite-gated, so `negotiated_initiator_suite` returning CLASSIC says nothing
# about it. Pin the call, never the suite.

if copy_says(r"PQXDH"):
    repo_claim(
        "pqxdh-initiator", CORE, "src/orchestration/orchestrator/session_opening.rs",
        r"mlkem1024_encapsulate\(&choice\.kyber_public\)", True,
        "The site claims PQXDH but the orchestrator no longer encapsulates to the "
        "peer's Kyber prekey. Either the path moved or PQXDH is gone.",
    )
    repo_claim(
        "pqxdh-responder", CORE, "src/orchestration/orchestrator/session_opening.rs",
        r"fn responder_kem", True,
        "No responder-side PQ contribution on iOS — a claimed PQXDH with no receiver.",
    )
    repo_claim(
        "pqxdh-prekeys-published", IOS, "ConstructMessenger/Services/Crypto/KyberPrekeyService.swift",
        r"publishIfNeeded|uploadPreKeys", True,
        "Registration no longer publishes Kyber prekeys, so peers cannot encapsulate to us.",
    )

# PQXDH v2 carries the post-quantum contribution in the first message. The old
# msg0/classical-only check was retired with PQCKeyManager; the three checks above
# cover the current initiator, responder and prekey-publishing paths.
# Two parameter sets are deployed since PQXDH v2 (2026-09-25): ML-KEM-1024 for prekeys and the
# handshake, ML-KEM-768 only inside the Suite 3 ratchet. The check below used to be the only one,
# and it passed for three days while the site said "ML-KEM-768 at session setup" — suite_id.rs
# names 768 for the ratchet, so the string was found and the claim was wrong. Pin each size to
# the role the copy gives it.
if copy_says(r"ML-KEM-1024"):
    repo_claim(
        "ml-kem-1024-handshake", CORE, "src/crypto/pq_x3dh.rs", r"MlKem1024", True,
        "The site says the handshake uses ML-KEM-1024; the core no longer has an ML-KEM-1024 path.",
    )
if copy_says(r"ML-KEM-768"):
    repo_claim(
        "ml-kem-768-ratchet", CORE, "src/suite_id.rs", r"ML-KEM-768", True,
        "ML-KEM-768 is claimed but not named in the core's suite definitions.",
    )
check(
    "ml-kem-768-not-at-handshake",
    not re.search(r"ML-KEM-768[^.。]{0,160}(prekey|предключ|プリキー)", COPY, re.IGNORECASE),
    "The copy ties ML-KEM-768 to the recipient's prekey / session setup. Since PQXDH v2 the "
    "handshake is ML-KEM-1024; 768 is only the Suite 3 ratchet.",
)

if copy_says(r"ML-DSA-65"):
    repo_claim(
        "ml-dsa-65", CORE, "src/crypto/hybrid_signature.rs", r"MlDsa65", True,
        "Hybrid ML-DSA-65 signatures are claimed; the core no longer implements them.",
    )

# What is *not* post-quantum. Until 2026-10-01 the copy described the handshake accurately and
# said nothing about the layers around it, so "every conversation is end-to-end encrypted with a
# combination of classical and post-quantum algorithms" read as "everything is post-quantum". The
# sealed-sender box is the first of those layers (protocol book, Threat Model — Post-quantum
# coverage, `PQC-1`). While it is X25519-only, every locale must point at the coverage table.
sealed = read(CORE / "src/crypto/sealed_sender/mod.rs") if CORE.exists() else None
if sealed is None:
    check("pq-coverage-caveat", None, "construct-core not checked out")
else:
    sealed_is_classical = "fn seal_to_x25519_public" in sealed and "MlKem" not in sealed
    for lang in ("en", "ru", "ja", "hy", "fr", "uk", "tr"):
        raw = read(SITE / f"i18n/{lang}.json") or ""
        check(
            f"pq-coverage-caveat-{lang}",
            (not sealed_is_classical) or "#post-quantum-coverage" in raw,
            f"i18n/{lang}.json claims post-quantum but does not link the coverage table, while the "
            "core's sealed-sender box is still X25519 only. Say which layers are classical.",
        )

# The PQ ratchet is not negotiated: since PQXDH v2 every session runs it (suite 4). The copy said
# "sessions that negotiate it also re-key" in all three languages.
check(
    "pq-ratchet-not-negotiated",
    not copy_says(r"negotiate[^.]{0,40}re-key|sessions that negotiate it|договорившиеся об этом|которые об этом договорились|ネゴシエートできた"),
    "The copy says the post-quantum ratchet is negotiated. Every session runs it.",
)
# Hybrid signatures are required on every Kyber prekey; "Ed25519 today, hybrid in progress" was
# the state before PQXDH v2.
check(
    "hybrid-signatures-not-future",
    not copy_says(r"Ed25519</strong> today|Ed25519</strong> сегодня|現在は Ed25519</strong>"),
    "The copy says signatures are Ed25519 only today; hybrid signatures are required on every "
    "post-quantum prekey.",
)

# ── Retired names ────────────────────────────────────────────────────────────

# Session healing and END_SESSION were removed from the core on 2026-09-27/28: an unreadable
# message is answered with a decryption error that names the session state. The FAQ described
# "automatic session healing" for months after nothing healed.
if CORE.exists():
    healing_gone = not (CORE / "src/orchestration/healing_queue.rs").exists()
    check(
        "no-session-healing-claim",
        not (healing_gone and copy_says(r"session healing|«лечение»|セッション自己修復|session heal")),
        "The copy describes session healing; the core has no healing since 2026-09-27 "
        "(decisions/sessions-renew-by-sending.md).",
    )

check(
    "no-construct-engine",
    not copy_says(r"ConstructEngine"),
    "ConstructEngine was deleted on 2026-07-28. The transport is construct-transport.",
)

# ── Identity and discovery ───────────────────────────────────────────────────

if copy_says(r"keyed hash|HMAC|ключев\w+ хеш|鍵付きハッシュ"):
    repo_claim(
        "username-is-hmac", SERVER, "crates/construct-crypto/src/username.rs",
        r"HmacSha256|Hmac<", True,
        "The site says usernames are stored as a keyed hash; the server no longer uses HMAC.",
    )

if copy_says(r"discovery is off|not discoverable|until you turn discovery on|пока вы не включите обнаружение|発見可能設定"):
    ok = None
    mig = SERVER / "shared/migrations/038_user_discoverable.sql"
    if SERVER.exists():
        t = read(mig)
        ok = bool(t and re.search(r"searchable\s+BOOLEAN\s+NOT NULL\s+DEFAULT\s+FALSE", t, re.I))
    check(
        "discovery-off-by-default", ok,
        "The site says an account is not discoverable by default; migration 038 no longer "
        "defaults `searchable` to FALSE. A later migration may have changed it — check.",
    )

# ── Invites ──────────────────────────────────────────────────────────────────

# This check used to read `unwrap_or(300)` / `(60..=3600)` in invite_core.rs and
# reported green while the site said five minutes and the apps had moved to twelve
# hours. Those two numbers belong to `generate_invite` — a server-issued-token RPC
# with no caller — not to the signed dynamic invite the site is describing. A check
# pinned to the wrong constant is worse than none: it answers the question.
#
# The TTL a user experiences lives in two repositories, and this script is the only
# place that has both checked out, so it is the only place the two can be compared.

INVITE_TTL_SECONDS = None
_ttl_sources: dict[str, int | None] = {}

if CORE.exists():
    # The apps ask the core since 0.88.0 (`inviteLinkTtlSeconds`).
    t = read(CORE / "src/invite.rs")
    m = t and re.search(r"LINK_TTL_SECONDS:\s*u32\s*=\s*([\d_]+);", t)
    _ttl_sources["core"] = int(m.group(1).replace("_", "")) if m else None
if SERVER.exists():
    t = read(SERVER / "crates/crypto-agility/src/invites.rs")
    m = t and re.search(r"INVITE_TTL_SECONDS:\s*i64\s*=\s*([\d_]+)", t)
    _ttl_sources["server"] = int(m.group(1).replace("_", "")) if m else None

if len(_ttl_sources) == 2:
    core_ttl, server_ttl = _ttl_sources["core"], _ttl_sources["server"]
    check(
        "invite-ttl-client-server-agree", None if None in (core_ttl, server_ttl)
        else core_ttl == server_ttl,
        f"construct-core LINK_TTL_SECONDS={core_ttl} but construct-server "
        f"INVITE_TTL_SECONDS={server_ttl}. The server checks expiry first, so the "
        "shorter one wins and the sender's app shows a link it believes is live.",
    )
    if core_ttl == server_ttl:
        INVITE_TTL_SECONDS = core_ttl
else:
    check("invite-ttl-client-server-agree", None, "both repos needed to compare")

# A QR code is shown on a screen for a moment, so it lives far shorter than a
# link: construct-core `invite::QR_TTL_SECONDS`, which both apps ask for.
# Until 2026-10-05 this check knew only the link's lifetime and failed copy that
# correctly said a QR lasts five minutes.
QR_TTL_SECONDS = None
if CORE.exists():
    t = read(CORE / "src/invite.rs")
    m = t and re.search(r"QR_TTL_SECONDS:\s*u32\s*=\s*([\d_]+);", t)
    QR_TTL_SECONDS = int(m.group(1).replace("_", "")) if m else None

# What the copy says, against what the code does. Add a spelling here when the copy
# changes — the point is that the sentence and the constant cannot drift apart
# silently, not that any particular wording is blessed.
_SPELLED_TTL = {
    r"five minutes|пять минут|5分": ("QR", lambda: QR_TTL_SECONDS, 300),
    r"twelve hours|двенадцать часов|12時間": ("link", lambda: INVITE_TTL_SECONDS, 43_200),
}
for pattern, (what, actual, seconds) in _SPELLED_TTL.items():
    if copy_says(pattern):
        check(
            f"invite-ttl-copy-{seconds}s", None if actual() is None
            else actual() == seconds,
            f"The site spells the {what} invite lifetime as {seconds} s, the apps use "
            f"{actual()} s.",
        )

# ── Message retention ────────────────────────────────────────────────────────
#
# The server never deletes a message because it was delivered: deletion is
# retention only — `MAXLEN ~` on XADD plus an hourly age sweep
# (construct-server decisions/minimal-server-delivery.md). Until 2026-10-05 the
# home page and the privacy policy both said messages were removed on delivery,
# and the policy said so in a table.
#
# The sweep's age is `construct_queue::MAILBOX_MAX_AGE_DAYS`. Until 2026-10-11 this
# read a literal out of messaging-service/src/main.rs; the literal became that constant
# on 2026-10-05, the pattern stopped matching, and every retention claim on the site
# was SKIPPED for six days while the server moved from 30 days to 7. A source the
# checker cannot find is now a failure, not a skip.

MEDIA_DAYS = 7  # media lives a week too; a "7 days" next to "retention" may be about it
RETENTION_DAYS = None
if SERVER.exists():
    t = read(SERVER / "crates/construct-queue/src/lib.rs")
    m = t and re.search(r"pub const MAILBOX_MAX_AGE_DAYS: u64 = (\d+);", t)
    RETENTION_DAYS = int(m.group(1)) if m else None
    check(
        "mailbox-retention-source",
        RETENTION_DAYS is not None,
        "construct-server is checked out, but MAILBOX_MAX_AGE_DAYS was not found in "
        "crates/construct-queue/src/lib.rs. Find where the age sweep's value lives now "
        "and read it from there.",
    )

check(
    "messages-not-deleted-on-delivery",
    not copy_says(
        r"(deleted|removed) (immediately )?(upon|after|on) (confirmed )?deliver"
        r"|until (they are|it is) delivered[^.]{0,40}(removed|deleted)"
        r"|удаляются (сразу )?после (подтверждённой )?доставки|до доставки, после чего удаляются"
        r"|配送されるまでの短い間"
    ),
    "The copy says messages are deleted when delivered. The server deletes by "
    "retention only (size cap + age sweep), never on ACK.",
)
for days in (int(d) for d in re.findall(r"(\d+)\s*(?:days|дней|日)", "\n".join(
        re.findall(r"[^\n]{0,80}(?:mailbox|почтов|メールボックス|retention|сроку хранения|保存期限)[^\n]{0,120}", site_copy())))):
    if days == MEDIA_DAYS and days != RETENTION_DAYS:  # about media, not the mailbox
        continue
    check(
        f"mailbox-retention-{days}d", None if RETENTION_DAYS is None else RETENTION_DAYS == days,
        f"The copy gives the mailbox retention as {days} days; messaging-service sweeps "
        f"at {RETENTION_DAYS}.",
    )

# ── Registration is not limited by address ───────────────────────────────────
# Until 2026-11-24 the policy said registration limits used a salted hash of the
# address; the server removed those limits and the hash (construct-server #188).
if SERVER.exists():
    sources = {
        p: read(p) or ""
        for d in ("identity-service/src", "crates/construct-auth-service/src", "crates/construct-pow/src")
        for p in sorted((SERVER / d).rglob("*.rs"))
        if "tests" not in str(p.relative_to(SERVER))
    }
    check("registration-sources", len(sources) > 5,
          "construct-server is checked out, but the registration code was not found where "
          "this check reads it. Find where it lives now and read it from there.")
    readers = [str(p.relative_to(SERVER)) for p, t in sources.items()
               if re.search(r"x-forwarded-for|x-real-ip|client_ip|remote_addr", t, re.IGNORECASE)]
    check("registration-reads-no-address", not readers,
          f"Privacy 2.10 says registration and proof-of-work have no limit by address, but "
          f"the address is read in: {', '.join(readers)}.")
else:
    check("registration-reads-no-address", None, "construct-server not checked out")
check(
    "no-hashed-address-claimed",
    not copy_says(r"salted|с солью|із сіллю|salé\b|tuzlan|ソルト|աղով"),
    "The copy speaks of a salted hash. The server has hashed no address since 2026-11-24.",
)

# ── Sealed sender is not a setting ───────────────────────────────────────────
check(
    "sealed-sender-not-a-switch",
    not copy_says(r"stealth.{0,4} switch|переключатель «стелс»|「ステルス」の切り替え"),
    "The copy calls sealed sender a switch. It is always on in release builds "
    "(iOS StealthPolicy, Android stealth/StealthPolicy); there is nothing to switch.",
)

# ── Telemetry ────────────────────────────────────────────────────────────────

if copy_says(r"no third-party|Firebase|Crashlytics|Sentry"):
    ok = None
    resolved = IOS / "ConstructMessenger.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved"
    if IOS.exists():
        t = read(resolved)
        if t:
            trackers = ("firebase", "crashlytics", "sentry", "amplitude",
                        "segment", "mixpanel", "appsflyer", "adjust", "datadog")
            hit = [n for n in trackers if n in t.lower()]
            ok = not hit
            if hit:
                detail_extra = f" Found: {', '.join(hit)}."
            else:
                detail_extra = ""
    check(
        "no-tracker-sdks", ok,
        "The site says there are no third-party trackers; an analytics SDK is now a "
        "dependency." + (detail_extra if ok is False else ""),
    )

if copy_says(r"no diagnostic log|write no log|no logs? to disk|не пишут.{0,20}лог|ログ"):
    repo_claim(
        "release-writes-no-log", IOS, "ConstructMessenger/Utilities/LogCollector.swift",
        r"#if DEBUG \|\| INTERNAL_TOOLS", True,
        "The site says release builds write no log to disk; LogCollector's build gate changed.",
    )

# privacy.s2_12: a Beta records only when asked, and for three days. The text was agreed before the
# code was in develop, so until then these fail on purpose: the policy must not be published first.
if copy_says(r"beta version can record a technical log"):
    repo_claim(
        "beta-log-off-until-asked", IOS, "ConstructMessenger/Utilities/LogRecording.swift",
        r"#else\s+static let unset = LogRecording\.off", True,
        "The policy says a beta records a log only if the person turns it on (privacy.s2_12.p2).",
    )
    repo_claim(
        "beta-log-three-days", IOS, "ConstructMessenger/Utilities/LogRecording.swift",
        r"static let days = 3\b", True,
        "The policy says the log is kept for three days at most (privacy.s2_12.p2).",
    )

# ── Anti-spam ────────────────────────────────────────────────────────────────

m = re.search(r"(\d+)\s*(?:messages\s*)?in\s*(\d+)\s*seconds", COPY, re.IGNORECASE)
if m:
    claimed_n, claimed_s = m.group(1), m.group(2)
    ok = None
    if IOS.exists():
        t = read(IOS / "ConstructMessenger/Services/AntiSpam/IncomingFloodGuard.swift")
        if t:
            n = re.search(r"burstThreshold\s*=\s*(\d+)", t)
            s = re.search(r"windowDuration:\s*TimeInterval\s*=\s*(\d+)", t)
            ok = bool(n and s and n.group(1) == claimed_n and s.group(1) == claimed_s)
    check(
        "flood-guard-numbers", ok,
        f"The site says ~{claimed_n} messages in {claimed_s} seconds; IncomingFloodGuard "
        "no longer uses those numbers.",
    )

if copy_says(r"Argon2id"):
    ok = None
    if SERVER.exists():
        hits = list(SERVER.rglob("*.rs"))
        ok = any("argon2" in (read(p) or "").lower() for p in hits[:4000])
    check("argon2id-pow", ok, "Argon2id proof-of-work is claimed but not found in the server.")

# ── Disclosure policy (decisions/public-copy-discloses-no-operational-status) ─
#
# The app is forbidden from showing these; the website is more public than the
# app. "construct-veil" as a repository name in the licensing list is identity,
# not a reachability coordinate, so it is allowed — the bare product name is not.

for label, term, why in (
    ("obfs4", r"\bobfs4\b", "names a specific obfuscation transport"),
    ("webtunnel", r"\bWebTunnel\b", "names a specific obfuscation transport"),
    ("veil-front", r"veil-front", "names the live front implementation"),
):
    check(
        f"no-mechanism-name-{label}",
        not copy_says(term),
        f"Public copy {why} ({term}). decisions/public-copy-discloses-no-operational-status: "
        "publish design, never operational status.",
    )

check(
    "no-bare-veil-name",
    not re.search(r"(?<!construct-)\bVEIL\b", COPY),
    "Public copy uses the internal codename VEIL. The app says 'censorship protection'; "
    "so should the site. `construct-veil` as a repo name is fine.",
)

check(
    "no-regional-status",
    not copy_says(r"throttled (by|in) .{0,30}(region|some regions|RU\b)"),
    "Public copy reports where circumvention currently does or does not work — that is a "
    "free effectiveness report for whoever is doing the blocking.",
)

# ── Donation addresses ───────────────────────────────────────────────────────
#
# DONATE.md is PGP-signed and says so: "If an address shown on the website ever
# differs from what is committed here, trust this file, not the page." Nothing
# enforced that. The QR images are the sharper risk — most people scan rather
# than read, and a swapped QR passes every text comparison.

donate = read(SITE / "DONATE.md")
if donate:
    want = {}
    m = re.search(r"^(4[0-9A-Za-z]{94,105})$", donate, re.M)
    if m:
        want["xmr"] = m.group(1)
    m = re.search(r"^(bc1[0-9a-z]{20,60})$", donate, re.M)
    if m:
        want["btc"] = m.group(1)

    for kind, addr in want.items():
        check(
            f"donate-{kind}-in-copy",
            addr in COPY,
            f"The {kind.upper()} address published on the site is not the one in the signed "
            f"DONATE.md. Verify with `gpg --verify DONATE.md.asc DONATE.md` before changing "
            f"anything.",
        )
        # Any address of that shape on the site must be *the* address.
        pat = r"4[0-9A-Za-z]{94,105}" if kind == "xmr" else r"bc1[0-9a-z]{20,60}"
        rogue = {a for a in re.findall(pat, COPY)} - {addr}
        check(
            f"donate-{kind}-no-rogue",
            not rogue,
            f"The site carries a second {kind.upper()}-shaped address: {sorted(rogue)[:1]}",
        )

    for kind, addr in want.items():
        f = SITE / f"qr-{kind}.svg"
        if not f.exists():
            continue
        try:
            sys.path.insert(0, str(SITE / "scripts"))
            from qr_modules import check as qr_check
            verdict = qr_check(str(f), addr)
        except Exception as e:                      # qrencode missing, parse change
            check(f"donate-{kind}-qr", None, f"could not verify: {e}")
            continue
        check(
            f"donate-{kind}-qr",
            verdict.startswith("MATCH"),
            f"qr-{kind}.svg does not encode the signed {kind.upper()} address ({verdict}). "
            f"A swapped QR is invisible to every text check on this page.",
        )

# ── The two identity spaces ──────────────────────────────────────────────────
#
# The privacy policy said the User ID was "derived mathematically from your
# device's cryptographic Identity Key". It is not: the server inserts
# gen_random_uuid(). What IS a hash of the identity key is the *Device ID*
# (hex(SHA256(pk)[0..16])), a different identifier in a different space —
# exactly the confusion AGENTS.md flags as CRITICAL, here leaking into a legal
# document. It also had the privacy argument backwards: a derived id is
# computable by anyone holding the public key, a random UUID is not.
#
# Both halves are pinned, because either drifting alone re-opens the claim.

repo_claim(
    "user-id-is-server-random",
    SERVER, "crates/construct-db/src/devices.rs",
    r"INSERT INTO users\s*\([^)]*\bid\b[^)]*\)\s*VALUES\s*\(\s*gen_random_uuid\(\)",
    present=True,
    detail="users.id is no longer gen_random_uuid(). The policy says the User ID is a "
           "random UUID the server generates and is not derived from your keys — "
           "re-read the INSERT before touching privacy.s2_1.li3.",
)

repo_claim(
    "device-id-is-hash-of-identity-key",
    CORE, "src/device_id.rs",
    r"fn derive_device_id\(identity_public_key: &\[u8\]\)",
    present=True,
    detail="derive_device_id() changed shape. The policy says the Device ID is a hash "
           "of the public Identity Key (privacy.s2_1.li3b) — verify before shipping.",
)

# The first version of this check matched only "derived|выведен|導出", because that
# is the wording of the one instance I had found. It passed green while a second
# copy of the same false claim sat in privacy.s8_1.p2 saying "cryptographic hash"
# — a checker written against the sample instead of against the claim. The claim
# is "the User ID is a function of something", however that is phrased.
if copy_says(r"user\s*id"):
    check(
        "user-id-not-claimed-derived",
        not copy_says(
            # The gap must not cross a sentence end OR a string boundary: strings are
            # concatenated to form the corpus, and "[^.!?]" happily matched the
            # newline between them — fusing the Japanese User ID line to the Device
            # ID line that follows it, which legitimately says "hash". Japanese ends
            # sentences with "。", so that has to stop the gap too.
            r"user\s*id[^.!?。\n]{0,160}"
            r"(derived|derive|выведен|производн|"
            r"(cryptographic |криптографическ\w+ )?(hash|хеш|хэш|ハッシュ)|"
            # Japanese negates after the verb, so the stem alone matches the
            # sentence that says the opposite: 導出されておらず = "is NOT derived".
            r"導出(?![^。]{0,14}(おらず|いません|いない|ありません|ず))|"
            r"from your .{0,30}key|из .{0,30}ключа)"
        ),
        "The copy says the User ID is a hash of, or derived from, something. It is "
        "gen_random_uuid() on the server — a value with no preimage. Being a function "
        "of a key would be WORSE here: anyone holding that public key could recompute "
        "it. Derivation belongs to the Device ID (privacy.s2_1.li3b), not the User ID.",
    )

# ── Calls carry video ────────────────────────────────────────────────────────
#
# Until 2026-10-11 this section held the opposite: video had never been started,
# so the copy was forbidden to claim it. Video calls shipped on iOS on 2026-10-08
# (CallsFeature.videoDefault = true; Android has them too), and the policy went on
# saying "Video calling is not implemented" — this check, still asserting the old
# flag, was what failed and blocked every push of the site until the copy caught up.
#
# Now: the flag in the app says video is on, and the copy must not say it is
# missing or still to come. If video is ever switched off again, the first check
# fails and points at the copy.

repo_claim(
    "video-calls-shipped",
    IOS, "ConstructMessenger/Services/Calls/CallsFeature.swift",
    r"static let videoDefault = true",
    present=True,
    detail="Video calling is no longer on by default in the iOS app. If it was switched "
           "off, the privacy policy (privacy.s2_7.*) has to stop describing it and the "
           "roadmap has to list it again.",
)

# Per locale and per key, not across the whole site: the policy is English in
# privacy.html (the no-JS fallback), so a sentence dropped from en.json alone is still "on the site".
def locale_value(lang: str, key: str) -> str:
    raw = read(SITE / f"i18n/{lang}.json")
    return json.loads(raw).get(key, "") if raw else ""

VIDEO_PLANNED = r"video calls?|видеозвонк|ビデオ通話|տեսազանգ|appels? vidéo|відеодзвін|görüntülü arama"
for lang in ("en", "ru", "ja", "hy", "fr", "uk", "tr"):
    check(
        f"video-calls-not-on-roadmap-{lang}",
        not re.search(VIDEO_PLANNED, locale_value(lang, "home.roadmap.t10"), re.I),
        f"home.roadmap.t10 ({lang}) lists video calls as still to come. They ship on "
        "iOS and Android (CallsFeature.videoDefault).",
    )
    policy = locale_value(lang, "privacy.s2_7.p2")
    check(
        f"video-calls-not-called-missing-{lang}",
        not re.search(r"video calling is not implemented|Видеозвонков нет", policy, re.I),
        f"privacy.s2_7.p2 ({lang}) says video calls do not exist. They ship on iOS and "
        "Android (CallsFeature.videoDefault).",
    )
    check(
        f"video-calls-server-sees-type-{lang}",
        bool(re.search(r"whether a call starts as a voice or a video call"
                       r"|начинается звонок как аудио- или как видеозвонок"
                       r"|通話が音声通話として始まるのかビデオ通話として始まるのか"
                       r"|զանգը սկսվում է որպես ձայնային, թե որպես տեսազանգ"
                       r"|si un appel commence en audio ou en vidéo"
                       r"|чи починається дзвінок як аудіо- чи як відеодзвінок"
                       r"|aramanın sesli mi görüntülü mü başladığını", policy)),
        f"privacy.s2_7.p2 ({lang}) no longer says the server learns whether a call starts "
        "as voice or video. It does: `hasVideo` goes in InitiateCall so the callee's phone "
        "rings as video (client/specs/VIDEO_CALLS_DESIGN.md, three questions).",
    )

# ── A second device, group chats, desktop builds ─────────────────────────────
#
# Until 2026-12-30 /technical said "no sync between your devices" while the FAQ, on the
# same site, explained how to link one, and the roadmap called the macOS client "on hold"
# and Windows and Linux "planned" while all three had published builds. One fact told on
# three pages and corrected on one. Per locale: a sentence left behind in one language is
# what the reader of that language believes.

NO_SYNC = (r"\bno (?:groups?, (?:no )?channels?,? (?:or|no) )?sync between|нет групп, каналов, синхронизации"
           r"|немає груп, каналів, синхронізації|pas de synchronisation entre appareils"
           r"|cihazlar arası senkronizasyon yok|միջև համաժամեցում չկ|端末間の同期もありません")
for lang in ("en", "ru", "ja", "hy", "fr", "uk", "tr"):
    check(
        f"second-device-not-denied-{lang}",
        not re.search(NO_SYNC, locale_value(lang, "home.t4c"), re.I),
        f"home.t4c ({lang}) says devices do not sync, and faq.technical.p5 explains how to "
        "link a second one. Linking and history transfer are in the release build.",
    )
    check(
        f"desktop-builds-on-roadmap-{lang}",
        all(f"konstruct-msg/{repo}/releases" in locale_value(lang, "home.roadmap.t11")
            for repo in ("construct-apple", "construct-desktop")),
        f"home.roadmap.t11 ({lang}) does not link the macOS and the Windows/Linux builds.",
    )

# ── What the server and Apple do learn ───────────────────────────────────────
#
# The FAQ said the server does not see "your contact list", while the policy (2.4) said it
# keeps contact links as keyed hashes under a key it holds. The policy was right. The limits
# on /technical name both that and the caller's id in Apple's push, for as long as the
# server's code does it: when the code stops, these fail and the copy has to follow.

repo_claim(
    "contact-links-stored", SERVER, "shared/migrations/037_contact_links.sql", r"contact_links", True,
    "technical.limits.li2, faq.encryption.p5 and compare say contact links are stored as keyed hashes.",
)
repo_claim(
    "caller-id-in-voip-push", SERVER, "crates/construct-apns/src/types.rs", r"pub caller_id: String", True,
    "The VoIP push no longer names the caller: drop technical.limits.li3, the roadmap item "
    "(home.roadmap.t10) and the sentence in privacy.s2_5.li4.",
)
CONTACT_LIST_DENIED = (r"your contact list|ни списка контактов|ні списку контактів|ni votre liste de contacts"
                       r"|kişi listenizi görmez|կոնտակտների ցանկը|連絡先一覧も見えません")
for lang in ("en", "ru", "ja", "hy", "fr", "uk", "tr"):
    check(
        f"contact-links-not-denied-{lang}",
        not re.search(CONTACT_LIST_DENIED, locale_value(lang, "faq.encryption.p5"), re.I),
        f"faq.encryption.p5 ({lang}) says the server does not see the contact list. It keeps "
        "contact links as HMACs under its own key (privacy.s2_4.p2).",
    )

# ── /compare: other people's products change ─────────────────────────────────
#
# In the one month before the page was written WhatsApp began its post-quantum rollout and
# Signal let accounts without a number onto iOS. A comparison nobody re-reads is false
# within a season, and false about somebody else. Read the sources again, correct the rows,
# then move data-checked and compare.checked.

COMPARE_MAX_AGE_DAYS = 120
_checked = re.search(r'data-checked="(\d{4}-\d{2}-\d{2})"', read(SITE / "compare.html") or "")
_age = (datetime.date.today() - datetime.date.fromisoformat(_checked.group(1))).days if _checked else None
check(
    "compare-facts-fresh",
    _age is not None and 0 <= _age <= COMPARE_MAX_AGE_DAYS,
    f"/compare was last checked against its sources {_age} days ago (limit {COMPARE_MAX_AGE_DAYS}).",
)
check(
    "compare-date-shown",
    bool(_checked) and all(
        _checked.group(1)[:4] in locale_value(lang, "compare.checked")
        and str(int(_checked.group(1)[8:])) in locale_value(lang, "compare.checked")
        for lang in ("en", "ru", "ja", "hy", "fr", "uk", "tr")),
    "compare.checked names another day than data-checked in compare.html.",
)

# ── Social recovery ──────────────────────────────────────────────────────────
#
# Two different features share a vocabulary, and only one of them exists.
#
#   seed phrase / backup export   SHIPPED — Settings ▸ Account ▸ Export Backup
#                                 (ExportBackupView generates a mnemonic and
#                                 writes a backup file). faq.registration.p7 may
#                                 say so.
#   social recovery, SLIP-39      NOT BUILT — access reassembled from shards
#                                 handed to people you chose. Roadmap only.
#
# The home page described the second as design intent. It was not a false claim
# — it carried "(in development — not shipped)" — and it was removed as an
# editorial call: the site does not describe what does not exist. This check
# keeps the distinction from eroding into "we have social recovery".

# Checked per string, not across the corpus. Asking "does 'in progress' appear
# anywhere?" is how the video check came out tautological — the roadmap always
# contains it, so the answer is always yes and the assertion means nothing. The
# marker has to be in the SAME string as the mention.
SOCIAL = r"SLIP-?39|social recovery|социальн\w+ восстановлен|соціальн\w+ відновлен|sosyal kurtarma"
PLANNED = r"in progress|в работе|planned|roadmap|進行中|not shipped|не выпущено|Աշխատանքի մեջ|En cours|У роботі|Devam edenler" \
          r"|запланировано|заплановано|予定|պլանավորված|prévue|planlanıyor"

stray = [ln for ln in COPY.splitlines()
         if re.search(SOCIAL, ln, re.I) and not re.search(PLANNED, ln, re.I)]
if re.search(SOCIAL, COPY, re.I):
    check(
        "social-recovery-marked-unbuilt",
        not stray,
        "Social recovery / SLIP-39 is described without a planned marker in the same "
        "sentence. Sharded recovery is NOT built. What ships is a personal seed "
        "phrase (Settings ▸ Account ▸ Export Backup, ExportBackupView) — a different "
        "feature that happens to share the vocabulary. First offending line:\n       "
        + (stray[0][:160] if stray else ""),
    )

# ── Roadmap honesty ──────────────────────────────────────────────────────────

if copy_says(r"\bfederat"):
    check(
        "federation-marked-planned",
        copy_says(r"federation.{0,40}(planned|roadmap|2027)|(planned|roadmap).{0,40}federat"),
        "Federation is mentioned without being marked planned anywhere. It is not shipped.",
    )

# ── The READMEs say it too ───────────────────────────────────────────────────
#
# Everything above reads the *site*. That is where this file started, and it is
# why an external review on 2026-08-18 found six live contradictions that the
# checker had passed green a day earlier: the site said video is not
# implemented, and construct-messenger/README.md said "[x] Voice/video calls",
# three feet from a checker that already knew isVideoEnabled was false.
#
# A reader who is deciding whether to trust the cryptography does not respect
# the boundary between our website and our repositories. Neither should this.
#
# Read the READMEs as one more corpus and re-apply the claims that have already
# gone wrong once. Missing repos SKIP, they do not pass — same rule as
# repo_claim, for the same reason.

DOCS = (
    ("construct-core/README.md", CORE / "README.md"),
    ("construct-messenger/README.md", IOS / "README.md"),
    ("construct-server/README.md", SERVER / "README.md"),
)


def doc_lines(pattern: str, unless: str | None = None) -> list[str] | None:
    """Lines across every README matching `pattern`, or None if none could be read.

    `unless` exempts a line that carries its own correction. Without it the video
    check flagged the very line that says video is *not* implemented — the same
    tautology the social-recovery check above was written twice to avoid. A
    pattern that also matches the fix cannot tell you the fix is in place.
    """
    hits, read_any = [], False
    for label, path in DOCS:
        text = read(path)
        if text is None:
            continue
        read_any = True
        hits += [f"{label}: {ln.strip()[:150]}" for ln in text.splitlines()
                 if re.search(pattern, ln, re.I)
                 and not (unless and re.search(unless, ln, re.I))]
    return hits if read_any else None


def docs_must_not(name: str, pattern: str, detail: str,
                  unless: str | None = None) -> None:
    hits = doc_lines(pattern, unless)
    if hits is None:
        check(name, None, "no sibling README was readable")
        return
    check(name, not hits, detail + ("\n       " + "\n       ".join(hits[:3]) if hits else ""))


# The word means "an auditor looked at this". No auditor has. It sat in the core
# and iOS READMEs inside "the same audited code", where it was doing the work of
# "shared" — one implementation, not five — and read as a credential we do not
# hold. Re-earn it by publishing a report, not by re-typing it.
docs_must_not(
    "readme-does-not-claim-audited",
    r"\baudited\b",
    "A README calls our own code audited. No external security audit has been "
    "done — the site says so on the roadmap. Use 'shared' when the point is one "
    "implementation across platforms.",
)

# construct-core/README.md is the authority: "not yet activated on the wire".
# Anything that describes the hybrid signature in plain present tense contradicts
# the one document that tracks it.
core_readme = read(CORE / "README.md")
if core_readme and re.search(r"not yet activated on the wire", core_readme, re.I):
    stray_pq = [ln for ln in COPY.splitlines()
                if re.search(r"ML-DSA", ln, re.I)
                and not re.search(r"not yet active|not active|implemented|in progress|"
                                  r"пока не задействован|реализован|planned|進行中|まだ", ln, re.I)]
    check(
        "ml-dsa-not-claimed-active",
        not stray_pq,
        "The copy describes ML-DSA signatures as in use. construct-core/README.md "
        "says they are 'not yet activated on the wire' — implemented is not active. "
        "First offending line:\n       " + (stray_pq[0][:160] if stray_pq else ""),
    )

# Multi-device is the case where the code is finished and the feature is not.
# Linking and SENDER_SYNC are implemented and unit-tested; no stand run has yet
# carried a copy through to a second device's transcript, so nothing has been
# seen working on hardware. construct-messenger/README.md is the authority and
# keeps it under "In progress / planned" until a run does.
#
# Deriving this from the presence of the code would assert the wrong thing —
# the code is there. What is missing is evidence, and the README is where we
# record having it.
ios_readme = read(IOS / "README.md")
if ios_readme:
    planned = ios_readme.split("### In progress / planned")[-1]
    if re.search(r"multi-?device", planned, re.I):
        # A question is not a claim. The FAQ heading "Поддерживается ли несколько
        # устройств?" cannot carry a planned marker — its answer does, in the next
        # string — and flagging it would push the marker into the question, which
        # is how FAQ headings stop reading like questions.
        stray_md = [ln for ln in COPY.splitlines()
                    if re.search(r"multi-?device|мультидевайс|нескольк\w+ устройств|複数.{0,4}デバイス", ln, re.I)
                    and not ln.rstrip().endswith(("?", "？"))
                    # "control paths (heartbeats, multi-device, session control) stay
                    # identified by design" names which internal path carries a sender.
                    # It is not an offer of the feature, and rewriting it to add a
                    # planned marker would make the sentence say something false about
                    # the protocol.
                    and not re.search(r"session control|heartbeat|control-пут|control path", ln, re.I)
                    and not re.search(r"in development|in progress|planned|roadmap|not yet|do not exist|"
                                      r"в разработк|планир|пока нет|開発中|まだ|進行中", ln, re.I)]
        check(
            "multi-device-not-claimed-working",
            not stray_md,
            "The copy presents multi-device as working. It is implemented but has "
            "never been confirmed on hardware — construct-messenger/README.md keeps "
            "it under 'In progress / planned'. Move it there first, then say so here. "
            "First offending line:\n       " + (stray_md[0][:160] if stray_md else ""),
        )

# Contact edges ARE stored — as HMAC-SHA256 of both account ids
# (037_contact_links.sql). "No social-graph metadata at rest" was false while
# that migration existed, and it is the kind of false that a reader checks in
# five minutes against a public schema.
if (SERVER / "shared/migrations/037_contact_links.sql").exists():
    docs_must_not(
        "no-absolute-social-graph-denial",
        r"no social.graph metadata at rest|does not track who messages whom",
        "A README denies storing the social graph. contact_links stores an edge "
        "per contact — blinded (HMAC of both ids), which defeats a database leak, "
        "but the server holds the key. Say that instead of denying the row.",
    )

# ── Report ───────────────────────────────────────────────────────────────────

for line in skipped:
    print(line)
# ── App controls the site names ──────────────────────────────────────────────
#
# The site tells people where to tap: "Settings ▸ Invite ▸ Copy link". Until
# 2026-10-12 nothing compared those words with the app, and they had drifted in
# every language at once — "Copy Contact Link" for a button called "Copy link",
# "tap Share Profile" for what is a switch called "Share my profile", "Lockdown"
# for what the Russian app calls «Режим защиты». A translation can be perfect and
# still send the reader looking for a label that does not exist.
#
# Each row: a site key and the app's Localizable.strings keys it must quote, in
# that locale's own app strings. Ukrainian and Turkish have no app locale, so the
# reader sees the English UI and the uk/tr copy carries the English label.
APP_LPROJ = {"en": "en", "ru": "ru", "ja": "ja", "fr": "fr", "hy": "hy-AM", "uk": "en", "tr": "en"}
APP_LABELS = {
    "add.err.empty": ("settings", "invite", "invite_copy_link"),
    "add.err.noapp": ("scan_qr_code", "paste_invite_link"),
    "faq.profile.p3": ("share_my_profile",),
    "faq.security.p3": ("lockdown_mode",),
    "faq.messages.status.failed.name": ("msg_status_failed",),
    "faq.testers.p5": ("diagnostics_logs", "diagnostics_share_logs"),
    "support.s4.p": ("settings", "desktop_settings_account", "danger_zone", "delete_account_row"),
}


def app_strings(lproj: str) -> dict | None:
    raw = read(IOS / f"ConstructMessenger/{lproj}.lproj/Localizable.strings")
    if raw is None:
        return None
    return dict(re.findall(r'^"((?:[^"\\]|\\.)*)"\s*=\s*"((?:[^"\\]|\\.)*)";', raw, re.M))


def _norm(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\u00a0", " ")
    return text.replace("\u2019", "'").casefold()


for lang, lproj in APP_LPROJ.items():
    site_raw = read(SITE / f"i18n/{lang}.json")
    if site_raw is None:
        continue
    site = json.loads(site_raw)
    app = app_strings(lproj)
    for key, app_keys in APP_LABELS.items():
        name = f"app-label-{lang}-{key}"
        if app is None:
            check(name, None, f"construct-messenger {lproj}.lproj not readable")
            continue
        missing = [app.get(k, k) for k in app_keys
                   if _norm(app.get(k, "\0")) not in _norm(site.get(key, ""))]
        check(name, not missing,
              f"{key} ({lang}) does not quote the app's label(s) {missing} "
              f"({lproj}.lproj). Name the control the way the app does.")

if skipped:
    print()

if failures:
    for line in failures:
        print(line)
    print(f"\n{len(failures)} claim(s) no longer match the code.")
    sys.exit(1)

# Without the sibling repos every repo_claim SKIPs and this printed "OK: every
# checked claim still matches the code" with exit 0 — true, vacuously, because
# nothing was checked. That is the reassuring shape this whole file exists to
# avoid, and it is the shape that let SessionQueueWiringTests read all-zeros for
# five weeks. "Could not check" is not "checked and fine", so it is not green.
#
# --allow-missing-repos is for the case where you know and accept it (a CI job
# that only lints the copy). It still prints what went unverified.
if skipped and "--allow-missing-repos" not in sys.argv:
    print(f"{len(skipped)} claim(s) COULD NOT BE CHECKED — the code they describe was not\n"
          "readable. This is not a pass. Check out the sibling repos beside this one, or\n"
          "pass --allow-missing-repos if you are deliberately linting copy alone.")
    sys.exit(2)

print(f"OK: {executed} claim(s) checked against the code"
      + (f"; {len(skipped)} skipped." if skipped else "."))
