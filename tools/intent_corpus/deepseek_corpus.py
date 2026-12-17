#!/usr/bin/env python3
"""Bounded DeepSeek paraphrase runner. Python 3.10+; no dependencies."""
from __future__ import annotations

import argparse
from copy import deepcopy
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import getpass
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys
import time
import unicodedata
import warnings
from urllib import error, request

ROOT = Path(__file__).resolve().parent
ENDPOINT = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-flash"
STYLE = ("plain", "colloquial")
BUCKETS = {"ok", "preview_only", "needs_input", "blocked"}
ROW_SCHEMA = "cde.intent.pilot/1"
MAX_REQUESTS = 8
MAX_OUTPUT_TOKENS = 768
MAX_ATTEMPTS_PER_BATCH = 2
MAX_RESPONSE_BYTES = 256 * 1024
MAX_REQUEST_BYTES = 16 * 1024
MAX_INPUT_BYTES = 5 * 1024 * 1024
KNOWN_FINISH = {"stop", "length", "content_filter", "tool_calls", "insufficient_system_resource"}
USAGE_FIELDS = ("prompt_tokens", "completion_tokens", "total_tokens",
                "prompt_cache_hit_tokens", "prompt_cache_miss_tokens")
SAFE_ID = re.compile(r"[A-Za-z0-9_.:-]{1,100}\Z")
JACCARD_THRESHOLD = 0.85


class Rejected(ValueError):
    """Static rejection code; never carries prompt, responses, or key."""


class TransportError(Exception):
    def __init__(self, code: str, *, retryable: bool = False):
        self.code, self.retryable = code, retryable
        super().__init__(code)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def to_json(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False)


def strict_json(raw: str | bytes) -> object:
    def unique_pairs(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                raise Rejected("duplicate_json_key")
            result[name] = value
        return result

    def no_constant(_):
        raise Rejected("invalid_json_constant")

    try:
        return json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=no_constant)
    except (ValueError, TypeError, RecursionError) as exc:
        if isinstance(exc, Rejected):
            raise
        raise Rejected("invalid_json") from None


def load_input(path: Path, *, lines: bool = False):
    with path.open("rb") as file:
        raw = file.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise Rejected("input_file_too_large")
    digest = hashlib.sha256(raw).hexdigest()
    if lines:
        return [strict_json(x) for x in raw.splitlines() if x.strip()], digest
    return strict_json(raw), digest


def normalized(text: str) -> str:
    normal = unicodedata.normalize("NFKC", text).casefold()
    keep_numeric = {i for match in re.finditer(r"[-+]?\d+(?:\.\d+)?%?", normal)
                    for i in range(match.start(), match.end())}
    return "".join(c for i, c in enumerate(normal)
                   if i in keep_numeric or unicodedata.category(c)[0] in {"L", "N"})


def grams(text: str) -> set[str]:
    if len(text) < 3:
        return {text}
    return {text[i:i+3] for i in range(len(text)-2)}


class Dedup:
    def __init__(self):
        self.exact: set[str] = set()
        self.shingles: list[tuple[set[str], str]] = []
        self.posting: dict[str, list[int]] = {}

    def register(self, text: str, family: str, *, canonical: bool = False) -> list[str]:
        key = normalized(text)
        if not key:
            raise Rejected("empty_normalized_text")
        if key in self.exact:
            raise Rejected("duplicate_exact")
        sample = grams(key)
        hits = Counter(i for g in sample for i in self.posting.get(g, ()))
        near_same_family = False
        for i, shared in hits.items():
            prior, prior_family = self.shingles[i]
            if not canonical and shared / (len(sample) + len(prior) - shared) >= JACCARD_THRESHOLD:
                if prior_family != family:
                    raise Rejected("near_duplicate_cross_family")
                near_same_family = True
        i = len(self.shingles)
        self.exact.add(key)
        self.shingles.append((sample, family))
        for g in sample:
            self.posting.setdefault(g, []).append(i)
        return ["near_duplicate_same_family"] if near_same_family else []


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class DeepSeek:
    def __init__(self, *, key: str, timeout: int):
        self._key = key
        self._timeout = timeout
        ctx = ssl.create_default_context()
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        self._opener = request.build_opener(
            request.ProxyHandler({}), NoRedirect(), request.HTTPSHandler(context=ctx)
        )

    def __call__(self, payload: dict) -> bytes:
        body = to_json(payload).encode("utf-8")
        if len(body) > MAX_REQUEST_BYTES:
            raise TransportError("request_too_large")
        req = request.Request(ENDPOINT, data=body, method="POST", headers={
            "Authorization": "Bearer " + self._key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        })
        try:
            deadline = time.monotonic() + self._timeout
            with self._opener.open(req, timeout=self._timeout) as response:
                raw = bytearray()
                while len(raw) <= MAX_RESPONSE_BYTES:
                    if time.monotonic() >= deadline:
                        raise TransportError("response_deadline", retryable=True)
                    chunk = response.read1(min(8192, MAX_RESPONSE_BYTES + 1 - len(raw)))
                    if not chunk:
                        break
                    raw.extend(chunk)
        except error.HTTPError as exc:
            status = exc.code
            exc.close()
            raise TransportError(f"http_{status}", retryable=status in {408, 429, 500, 502, 503, 504}) from None
        except (TimeoutError, OSError, error.URLError, http.client.HTTPException):
            raise TransportError("transport_failed", retryable=True) from None
        if len(raw) > MAX_RESPONSE_BYTES:
            raise TransportError("response_too_large")
        return bytes(raw)


@dataclass(frozen=True)
class ResponseMeta:
    finish: str | None = None
    usage: dict | None = None
    model: str | None = None


def provider_content(raw: bytes) -> tuple[str, ResponseMeta]:
    reply = strict_json(raw)
    if not isinstance(reply, dict):
        raise Rejected("malformed_provider_reply")
    usage = reply.get("usage")
    if isinstance(usage, dict):
        usage = {f: usage[f] for f in USAGE_FIELDS if type(usage.get(f)) is int and usage[f] >= 0}
    else:
        usage = None
    model = reply.get("model")
    if not isinstance(model, str) or not model.startswith("deepseek-") or not SAFE_ID.fullmatch(model):
        model = None
    choices = reply.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        return "", ResponseMeta("invalid_choices", usage, model)
    choice = choices[0]
    finish = choice.get("finish_reason")
    if not isinstance(finish, str) or finish not in KNOWN_FINISH:
        finish = "unknown_finish"
    message = choice.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return content if isinstance(content, str) else "", ResponseMeta(finish, usage, model)


def append_line(file, obj: dict):
    file.write(to_json(obj) + "\n")
    file.flush()
    os.fsync(file.fileno())


def write_json_file(path: Path, obj: dict):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(to_json(obj) + "\n", encoding="utf-8")
    tmp.replace(path)


def stdin_is_real_tty() -> bool:
    if not sys.stdin or not sys.stdin.isatty():
        return False
    if os.name == "nt":
        import ctypes
        import msvcrt

        try:
            handle = msvcrt.get_osfhandle(sys.stdin.fileno())
            mode = ctypes.c_uint32()
            return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))
        except (OSError, ValueError, AttributeError):
            return False
    return True


def data_secret(args) -> str:
    if args.prompt_key:
        if not stdin_is_real_tty():
            raise Rejected("key_prompt_requires_a_local_tty")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                key = getpass.getpass("DeepSeek API key (hidden, only used in this process): ")
        except (getpass.GetPassWarning, EOFError):
            raise Rejected("secure_key_prompt_unavailable") from None
    else:
        key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,200}", key):
        raise Rejected("missing_or_invalid_key_format")
    return key

# Matches only the fixed contract's text. Model output is data, never executed.
QUOTED = re.compile(r"「([^」]*)」")
NUMBER_UNIT = re.compile(r"(?<![A-Za-z])([-+]?[0-9]+(?:\.[0-9]+)?)\s*(毫秒|秒|%|倍|度)?")
PLAIN_DENIED = re.compile(r"(?:https?://|www\.|\bBearer\b|`|[<>])", re.IGNORECASE)
DIRECTION = re.compile(r"(?:向|往|朝)([左右上下])|([左右上下])侧")
TOKEN_GROUPS = {
    "parallel": ("同时", "并且同时", "同步", "一边", "并行"),
    "negation": ("不要", "别", "禁止", "不许", "不能", "不得", "不做"),
    "return": ("返回", "折返", "原路回", "沿原路回", "顺原路回"),
}


def clean_text(value: object) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= 160 or not value.strip():
        raise Rejected("invalid_candidate_length")
    value = value.strip()
    if PLAIN_DENIED.search(value) or any(unicodedata.category(c).startswith("C") for c in value):
        raise Rejected("candidate_not_plain_text")
    if not re.search(r"[\u3400-\u9fff]", value):
        raise Rejected("candidate_not_chinese_text")
    return value


def read_spec(path: Path):
    spec, digest = load_input(path)
    # Only this package's reviewed, synthetic canonical rows may be submitted.
    if digest != REVIEWED_SPEC_SHA256:
        raise Rejected("reviewed_spec_checksum_mismatch")
    if (
        not isinstance(spec, dict) or spec.get("schema") != ROW_SCHEMA
        or not isinstance(spec.get("seeds"), list) or not 1 <= len(spec["seeds"]) <= 20
        or spec.get("api_contract", {}).get("send_only") != ["seed_id", "canonical_text"]
    ):
        raise Rejected("bad_seed_manifest")
    seeds = {}
    for seed in spec["seeds"]:
        if (
            not re.fullmatch(r"[a-z]+_[0-9]+", seed["seed_id"])
            or seed["seed_id"] in seeds or seed["split"] != "pilot_train_only"
            or seed["target"]["expected_status"] not in BUCKETS
        ):
            raise Rejected("invalid_seed_row")
        clean_text(seed["canonical_text"])
        seeds[seed["seed_id"]] = seed
    return spec, digest, seeds


# File digest updated only if the reviewed Astra manifest changes.
REVIEWED_SPEC_SHA256 = "57d5b9dc3f040bcef5a459ac76834578b197cbe0fad79224fd335449be8b4dd9"


def choose_batches(seeds: dict, families: list[str] | None) -> list[list[dict]]:
    known = {seed["family_id"] for seed in seeds.values()}
    if families and not set(families) <= known:
        raise Rejected("unknown_family")
    groups = {}
    for seed in seeds.values():
        family = seed["family_id"]
        if not families or family in families:
            groups.setdefault(family, []).append(seed)
    batches: list[list[dict]] = []
    for group in groups.values():
        for batch in batches:
            if len(batch) + len(group) <= 5:
                batch.extend(group)
                break
        else:
            batches.append(group.copy())
    if len(batches) > 4 or any(len(b) > 5 for b in batches):
        raise Rejected("family_packing_exceeds_contract")
    return batches


def build_payload(spec: dict, batch: list[dict], max_tokens: int, *, retry: bool) -> tuple[dict, str]:
    canonical_only = [{k: seed[k] for k in ("seed_id", "canonical_text")} for seed in batch]
    messages = [
        {"role": "system", "content": spec["api_contract"]["prompt_zh"]},
        {"role": "user", "content": to_json({"seeds": canonical_only})},
    ]
    if retry:
        messages[0]["content"] += "请检查每个 ID 恰好两句，勿把结果放在代码块里；返回非空 JSON 对象。"
    prompt_hash = hashlib.sha256(to_json(messages).encode("utf-8")).hexdigest()
    return {
        "model": MODEL, "messages": messages, "stream": False,
        "max_tokens": max_tokens, "thinking": {"type": "disabled"},
        "response_format": {"type": "json_object"},
    }, prompt_hash


def reply_items(content: str, batch: list[dict]) -> dict[tuple[str, str], object]:
    if not content.strip():
        raise Rejected("empty_json_content")
    result = strict_json(content)
    if not isinstance(result, dict) or set(result) != {"items"}:
        raise Rejected("unexpected_response_fields")
    items = result["items"]
    if not isinstance(items, list) or not 1 <= len(items) <= 2 * len(batch):
        raise Rejected("invalid_item_count")
    ids = {seed["seed_id"] for seed in batch}
    proposed = {}
    for item in items:
        if not isinstance(item, dict) or set(item) != {"seed_id", "style", "text"}:
            raise Rejected("unexpected_item_fields")
        seed_id, style = item["seed_id"], item["style"]
        if not isinstance(seed_id, str) or seed_id not in ids or style not in STYLE:
            raise Rejected("unexpected_seed_or_style")
        key = seed_id, style
        if key in proposed:
            raise Rejected("duplicate_response_seed_style")
        proposed[key] = item["text"]
    return proposed


def lexical_review(text: str, seed: dict) -> list[str]:
    orig = seed["canonical_text"]
    issues = []
    if QUOTED.findall(text) != seed["target"]["quoted"] or len(QUOTED.findall(text)) != text.count("「") or text.count("「") != text.count("」"):
        issues.append("quoted_text_mismatch")
    a, b = [unicodedata.normalize("NFKC", QUOTED.sub("", s)) for s in (orig, text)]
    a_numbers, b_numbers = [NUMBER_UNIT.findall(s) for s in (a, b)]
    if a_numbers != b_numbers:
        issues.append("number_unit_or_order_mismatch")
    if DIRECTION.findall(a) != DIRECTION.findall(b):
        a_dirs, b_dirs = ([pair[0] or pair[1] for pair in DIRECTION.findall(s)] for s in (a, b))
        if a_dirs != b_dirs:
            issues.append("direction_or_order_mismatch")
    for typ, tokens in TOKEN_GROUPS.items():
        if any(q in a for q in tokens) != any(q in b for q in tokens):
            issues.append(f"{typ}_marker_mismatch")
    return issues


def scene_projection(scene):
    """Compare all executable tracks, nodes and cue groups; ignore only shot hints."""
    if scene is None:
        return None
    projection = deepcopy(scene)
    for cue in projection.get("cues", []):
        cue.pop("module_hint", None)
    return projection


class LocalReview:
    def __init__(self, spec: dict, repo: Path | None):
        self.references = {}
        self.service = None
        self.options = {k: spec["profile"][k] for k in ("theme_id", "fps", "seed", "locks")}
        if repo is None:
            return
        try:
            def read_git(*args):
                return subprocess.run(
                    ["git", "-C", str(repo), *args],
                    check=True, capture_output=True, text=True, timeout=10,
                ).stdout.strip()

            current_tree = read_git("rev-parse", "HEAD^{tree}")
            clean = not read_git("status", "--porcelain", "--untracked-files=all")
        except (OSError, subprocess.SubprocessError):
            raise Rejected("reference_repo_unavailable") from None
        # Publication through the GitHub API may change the commit metadata,
        # not the reviewed files. Pin the entire reference tree instead.
        if not clean or current_tree != "a73e333301dd472773adf4852634a998edda7b7f":
            raise Rejected("reference_repo_not_clean_or_tree_mismatch")
        # Explicitly provided trusted local checkout, not any code from the provider.
        # Disable pycache writes so this check does not modify the checkout.
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(repo.resolve()))
        from server.director_engine import CyberDirectorService
        self.service = CyberDirectorService(offline=True)
        for seed in spec["seeds"]:
            ref = self.compose(seed["canonical_text"])
            target = seed["target"]
            if ref["status"] != target["expected_status"] or (
                target["reason"] and target["reason"] not in {d["code"] for d in ref["diagnostics"]}
            ):
                raise Rejected("canonical_regression_status_or_reason_mismatch")
            fingerprint = seed["compiler_reference"]
            if fingerprint is not None:
                scene = ref["scene"]
                payload = json.dumps(scene, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
                if hashlib.sha256(payload.encode("utf-8")).hexdigest() != fingerprint["scene_sha256"]:
                    raise Rejected("canonical_regression_fingerprint_mismatch")
            self.references[seed["seed_id"]] = ref

    def compose(self, text: str):
        return self.service.compose(text, **self.options)

    def check(self, text: str, seed: dict, near_flags: list[str], *, source: str):
        bucket = seed["target"]["expected_status"]
        issues = lexical_review(text, seed)
        observed = None
        if self.service is None:
            issues.append("local_compiler_not_run")
        else:
            try:
                actual = self.compose(text)
            except Exception:
                issues.append("local_compiler_exception")
            else:
                observed = actual["status"] if actual["status"] in BUCKETS else None
                ref = self.references[seed["seed_id"]]
                if observed != bucket:
                    issues.append("compiler_status_mismatch")
                reason = seed["target"]["reason"]
                if reason and reason not in {d["code"] for d in actual["diagnostics"]}:
                    issues.append("compiler_reason_mismatch")
                if scene_projection(actual["scene"]) != scene_projection(ref["scene"]):
                    issues.append("executable_scene_mismatch")
                if actual["scene"] is None:
                    issues.append("no_executable_trace_requires_human_review")
        quarantine = any(issue != "local_compiler_not_run" for issue in issues)
        status = "quarantine" if quarantine else "candidate"
        if status == "candidate" and self.service is not None and not near_flags and source == "deepseek":
            status = "verified_silver"
        return {
            "bucket": bucket, "status": status, "observed_status": observed,
            "issues": sorted(set(issues) | set(near_flags)),
        }


def joined(seed: dict, style: str, text: str, provenance: dict, review: dict):
    fixed = {k: deepcopy(seed[k]) for k in (
        "seed_id", "family_id", "split", "contrast_axis", "target", "compiler_reference"
    )}
    return {
        "schema": ROW_SCHEMA, **fixed, "style": style, "text": text, "train_ready": False,
        "provenance": provenance, "review": review,
    }

MOCK_VARIANTS = {
    "quote_0": ("把标题「旋转」淡入，持续1秒。", "标题写「旋转」，让它用1秒淡入。"),
    "quote_1": ("用1秒淡入标题「不要旋转」。", "标题是「不要旋转」，慢慢淡入，时间1秒。"),
    "polarity_0": ("红色圆点向右移动1秒，同时旋转90度，旋转持续1秒。", "让红色圆点朝右移动1秒，同时转满90度，转动也是1秒。"),
    "polarity_1": ("让红色圆点向右移动1秒，但不要旋转。", "红色圆点往右移动1秒就行，别让它旋转。"),
    "asset_0": ("让齿轮贴图向左移动，时间2秒。", "齿轮贴图往左移动，要用2秒。"),
    "asset_1": ("把列车贴图向左移动，持续2秒。", "让列车贴图朝左移，移动2秒。"),
    "conflict_0": ("圆点先向右移动1秒，然后向左移动1秒。", "让圆点先朝右动1秒，再朝左动1秒。"),
    "conflict_1": ("圆点向右移动1秒，同时向左移动，左移也持续1秒。", "让圆点往右移动1秒，同时往左移动1秒。"),
    "orphan_0": ("让圆点原路返回，时间为1秒。", "圆点沿原路回去，用1秒。"),
    "ambiguous_0": ("让圆点移动，持续1秒。", "圆点动一下，时间1秒。"),
}
MOCK_FAMILIES = ["quote", "polarity", "asset", "conflict", "orphan", "ambiguous"]


def mock_content(batch: list[dict]) -> str:
    return to_json({"items": [
        {"seed_id": seed["seed_id"], "style": style, "text": line}
        for seed in batch for style, line in zip(STYLE, MOCK_VARIANTS[seed["seed_id"]])
    ]})


def new_dedup(seeds: dict):
    dedup = Dedup()
    for seed in seeds.values():
        dedup.register(seed["canonical_text"], seed["family_id"], canonical=True)
    return dedup


def record_usage(log, state: dict, *, batch_id: str, attempt: int, event: str, **details):
    append_line(log, {
        "batch_id": batch_id, "attempt": attempt, "event": event,
        "utc": utc_now(), **details,
    })
    if event == "request_started":
        state["requests_started"] += 1
    elif event == "request_finished":
        tokens = details.get("usage") or {}
        state["requests_unknown_usage"] += int(not all(
            k in tokens for k in ("prompt_tokens", "completion_tokens", "total_tokens")
        ))
        state["known_token_totals"].update(tokens)


def run(args) -> int:
    spec, digest, seeds = read_spec(args.spec)
    source = "deepseek" if args.command == "live" else "mock_offline"
    live = source == "deepseek"
    families = args.family if live else args.family or MOCK_FAMILIES
    batches = choose_batches(seeds, families)
    if not live and any(seed["seed_id"] not in MOCK_VARIANTS for b in batches for seed in b):
        raise Rejected("family_not_available_in_offline_fixture")
    review = LocalReview(spec, args.repo)
    # Preflight before making output or requests. Never read env credential on mock/validate.
    transport = None
    if live:
        if args.max_requests < len(batches):
            raise Rejected("request_budget_requires_smaller_complete_family_subset")
        transport = DeepSeek(key=data_secret(args), timeout=args.timeout)
    expected = {(s["seed_id"], style) for b in batches for s in b for style in STYLE}
    if args.out.exists():
        raise Rejected("output_directory_already_exists")
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = {
        "mode": source, "manifest_sha256": digest, "source_commit": spec["source_commit"],
        "families": sorted({s["family_id"] for b in batches for s in b}),
        "expected_rows": len(expected), "logical_batches": len(batches),
        "max_requests": args.max_requests if live else 0,
        "max_output_tokens_per_request": args.max_output_tokens if live else 0,
        "retry_enabled": bool(live and args.retry_once),
        "local_compiler_checked": review.service is not None,
        "train_ready": False,
    }
    write_json_file(args.out / "run_config.json", manifest)
    accepted = set()
    by_bucket, by_status, rejections = Counter(), Counter(), Counter()
    state = {
        "requests_started": 0, "requests_unknown_usage": 0, "known_token_totals": Counter(),
    }
    dedup = new_dedup(seeds)
    outcome = "running"
    try:
        with (args.out / "usage.jsonl").open("x", encoding="utf-8") as log:
            stop = False
            for i, batch in enumerate(batches, 1):
                batch_id = f"batch-{i:02d}"
                remaining = batch
                possible_attempts = MAX_ATTEMPTS_PER_BATCH if live and args.retry_once else 1
                for attempt in range(1, possible_attempts + 1):
                    if not remaining:
                        break
                    if live and (
                        state["requests_started"] >= args.max_requests
                        or (attempt > 1 and args.max_requests - state["requests_started"] <= len(batches) - i)
                    ):
                        break
                    payload, prompt_hash = build_payload(spec, remaining, args.max_output_tokens if live else 768, retry=attempt > 1)
                    sent_at = utc_now()
                    meta = ResponseMeta()
                    proposed = {}
                    code = "response_accepted"
                    retryable = True
                    if live:
                        record_usage(
                            log, state, batch_id=batch_id, attempt=attempt, event="request_started",
                            seed_ids=[s["seed_id"] for s in remaining],
                            requested_max_tokens=args.max_output_tokens,
                        )
                    try:
                        if live:
                            content, meta = provider_content(transport(payload))
                            if meta.finish != "stop":
                                retryable = meta.finish in {"length", "insufficient_system_resource"}
                                raise Rejected("incomplete_or_nontext_reply")
                        else:
                            content = mock_content(remaining)
                        proposed = reply_items(content, remaining)
                    except TransportError as exc:
                        code, retryable = exc.code, exc.retryable
                        stop = code in {"http_400", "http_401", "http_402", "http_403", "http_404"} or code.startswith("http_3")
                    except Rejected as exc:
                        code = str(exc)
                    except KeyboardInterrupt:
                        code, retryable = "interrupted", False
                        raise
                    finally:
                        if live:
                            record_usage(
                                log, state, batch_id=batch_id, attempt=attempt, event="request_finished",
                                status=code, finish_reason=meta.finish, usage=meta.usage,
                                response_model=meta.model,
                            )
                    if code != "response_accepted":
                        rejections[code] += 1
                    for seed in remaining:
                        for style in STYLE:
                            key = seed["seed_id"], style
                            if key in accepted:
                                continue
                            if key not in proposed:
                                if code == "response_accepted":
                                    rejections["missing_response_seed_style"] += 1
                                continue
                            try:
                                text = clean_text(proposed[key])
                                near_flags = dedup.register(text, seed["family_id"])
                            except Rejected as exc:
                                rejections[str(exc)] += 1
                                continue
                            inspected = review.check(text, seed, near_flags, source=source)
                            row = joined(seed, style, text, {
                                "provider": source, "model": (meta.model or MODEL) if live else None,
                                "generated_at_utc": sent_at, "prompt_sha256": prompt_hash, "batch_id": batch_id,
                            }, inspected)
                            with (args.out / (inspected["bucket"] + ".jsonl")).open("a", encoding="utf-8") as file:
                                append_line(file, row)
                            accepted.add(key)
                            by_bucket[inspected["bucket"]] += 1
                            by_status[inspected["status"]] += 1
                    remaining = [s for s in remaining if any((s["seed_id"], style) not in accepted for style in STYLE)]
                    if stop or not retryable:
                        break
                    if remaining and attempt < possible_attempts and live and args.max_requests - state["requests_started"] > len(batches) - i:
                        time.sleep(2)
                if stop:
                    break
        outcome = "complete" if accepted == expected else "partial"
    except KeyboardInterrupt:
        outcome = "interrupted"
    finally:
        summary = {
            **manifest, **state, "outcome": outcome, "accepted_rows": len(accepted),
            "by_bucket": dict(sorted(by_bucket.items())),
            "by_review_status": dict(sorted(by_status.items())),
            "rejections": dict(sorted(rejections.items())),
            "missing": [{"seed_id": k[0], "style": k[1]} for k in sorted(expected - accepted)],
            "finished_at_utc": utc_now(),
        }
        write_json_file(args.out / "summary.json", summary)
        print(to_json(summary))
    return 0 if outcome == "complete" else 2


def validate_output(args) -> int:
    spec, digest, seeds = read_spec(args.spec)
    config, _ = load_input(args.out / "run_config.json")
    summary, _ = load_input(args.out / "summary.json")
    if (
        not isinstance(config, dict) or not isinstance(summary, dict)
        or config.get("mode") not in {"mock_offline", "deepseek"}
        or config.get("manifest_sha256") != digest or summary.get("manifest_sha256") != digest
        or config.get("train_ready") is not False or summary.get("train_ready") is not False
    ):
        raise Rejected("invalid_run_metadata")
    source = config["mode"]
    log, _ = load_input(args.out / "usage.jsonl", lines=True)
    if source == "mock_offline" and (
        log or summary.get("requests_started") != 0 or summary.get("known_token_totals") != {}
    ):
        raise Rejected("mock_usage_must_be_empty")
    if source == "deepseek" and not any(
        isinstance(entry, dict) and entry.get("event") == "request_started" for entry in log
    ):
        raise Rejected("missing_live_audit")
    if args.require_live and source != "deepseek":
        raise Rejected("mock_not_eligible_for_live_intake")
    batches = choose_batches(seeds, config["families"])
    ids = {s["seed_id"] for batch in batches for s in batch}
    expected = {(sid, style) for sid in ids for style in STYLE}
    if config["expected_rows"] != len(expected):
        raise Rejected("invalid_expected_count")
    dedup = new_dedup(seeds)
    seen = set()
    by_bucket, by_review = Counter(), Counter()
    for bucket in sorted(BUCKETS):
        path = args.out / (bucket + ".jsonl")
        if not path.is_file():
            continue
        rows, _ = load_input(path, lines=True)
        for row in rows:
            required = set(spec["local_join"]["required_row_fields"]) | {"schema", "train_ready", "contrast_axis", "compiler_reference"}
            if not isinstance(row, dict) or set(row) != required:
                raise Rejected("invalid_joined_fields")
            seed = seeds.get(row["seed_id"])
            key = row["seed_id"], row["style"]
            if seed is None or key not in expected or key in seen:
                raise Rejected("unexpected_or_duplicate_row")
            if row["schema"] != ROW_SCHEMA or row["train_ready"] is not False or any(
                row[k] != seed[k] for k in ("family_id", "split", "contrast_axis", "target", "compiler_reference")
            ):
                raise Rejected("row_target_or_split_mutated")
            text = clean_text(row["text"])
            dedup.register(text, seed["family_id"])
            prov, review = row["provenance"], row["review"]
            if not isinstance(prov, dict) or set(prov) != set(spec["local_join"]["provenance"]) or prov["provider"] != source:
                raise Rejected("invalid_provenance")
            if source == "mock_offline" and prov["model"] is not None:
                raise Rejected("mock_must_not_claim_model")
            if source == "deepseek" and (
                not isinstance(prov["model"], str) or not prov["model"].startswith("deepseek-") or not SAFE_ID.fullmatch(prov["model"])
            ):
                raise Rejected("invalid_provider_model")
            if not isinstance(prov["prompt_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", prov["prompt_sha256"]):
                raise Rejected("bad_prompt_hash")
            if not isinstance(review, dict) or set(review) != set(spec["local_join"]["review"]):
                raise Rejected("invalid_review")
            if review["status"] not in {"candidate", "quarantine", "verified_silver"} or (
                source == "mock_offline" and review["status"] == "verified_silver"
            ):
                raise Rejected("invalid_review_tier")
            if review["bucket"] != bucket or bucket != seed["target"]["expected_status"]:
                raise Rejected("invalid_bucket")
            if not isinstance(review["issues"], list) or not all(
                isinstance(x, str) and SAFE_ID.fullmatch(x) for x in review["issues"]
            ) or review["observed_status"] not in (BUCKETS | {None}):
                raise Rejected("invalid_review_evidence")
            seen.add(key)
            by_bucket[bucket] += 1
            by_review[review["status"]] += 1
    missing = [{"seed_id": k[0], "style": k[1]} for k in sorted(expected - seen)]
    if (
        missing != summary["missing"] or len(seen) != summary["accepted_rows"]
        or dict(by_bucket) != summary["by_bucket"] or dict(by_review) != summary["by_review_status"]
    ):
        raise Rejected("summary_and_rows_disagree")
    if not missing and summary["outcome"] != "complete":
        raise Rejected("summary_incomplete")
    print(to_json({"validated": True, "rows": len(seen), "missing": len(missing),
                   "by_review": by_review, "source": source, "train_ready": False}))
    return 2 if missing else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="command", required=True)
    for command in ("mock", "live", "validate"):
        p = cli.add_parser(command)
        p.add_argument("--spec", type=Path, default=ROOT / "training_corpus_spec.json")
        p.add_argument("--out", type=Path, required=True)
        if command != "validate":
            p.add_argument("--family", action="append", help="Select a complete family; may repeat.")
            p.add_argument("--repo", type=Path, help="Trusted local CDE repository at the manifest's commit.")
        if command == "live":
            p.add_argument("--max-requests", type=int, required=True)
            p.add_argument("--max-output-tokens", type=int, required=True)
            p.add_argument("--retry-once", action="store_true", help="At most one retry per batch, inside --max-requests.")
            p.add_argument("--prompt-key", action="store_true", help="Read key using hidden prompt on a local terminal.")
            p.add_argument("--timeout", type=int, default=60)
        if command == "validate":
            p.add_argument("--require-live", action="store_true", help="Reject mock corpus unconditionally.")
    args = parser.parse_args(argv)
    if args.command == "live" and (
        not 1 <= args.max_requests <= MAX_REQUESTS
        or not 128 <= args.max_output_tokens <= MAX_OUTPUT_TOKENS
        or not 5 <= args.timeout <= 90
    ):
        parser.error("expected max requests 1–8, max output tokens 128–768, and timeout 5–90 seconds")
    try:
        return validate_output(args) if args.command == "validate" else run(args)
    except Rejected as exc:
        print("Stopped: " + str(exc), file=sys.stderr)
    except (OSError, TypeError, KeyError, ValueError, ImportError, RecursionError):
        print("Stopped: input, output, or reference could not be processed", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
