#!/usr/bin/env python3
"""Lightweight HTTP JSON API server for Cyber Difference Engine Frontend.

Serves:
  GET  /api/controls         (capabilities and aliases)
  POST /api/compose          (offline rules -> scene/1 + storyboard)
  POST /api/validate         (strict scene contract and approved asset checks)
  GET  /api/health
  GET  /api/catalog           (L1 primitives, L2 modules, L3 themes, transition matrix, prefabs)
  GET  /api/samples           (curated sample scripts from probe.jsonl & counterexamples.jsonl)
  POST /api/direct            (text -> BGE INT8 ONNX -> Utility AI Timeline DSL)
  POST /api/bridge/generate   (trigger Chrome Web Gemini Bridge for custom prefab generation)
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if __package__:
    from . import control_registry, scene_compiler, scene_validate
    from .director_engine import REPO_ROOT, CyberDirectorService, PlanningBlocked
else:
    import control_registry
    import scene_compiler
    import scene_validate
    from director_engine import REPO_ROOT, CyberDirectorService, PlanningBlocked

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

BRIDGE_SCRIPT = REPO_ROOT / "tools" / "gemini_web_bridge.mjs"
BRIDGE_LOCK = threading.Lock()

CURATED_SAMPLES = [
    {
        "id": "watchmaker_jam",
        "title": "钟表匠与摆轮卡死（叙事·高反差）",
        "style": "narrative",
        "theme_id": "THEME_BRASS_ARCHIVE",
        "text": (
            "老钟表匠摘下目镜，揉了揉发酸的鼻梁。\n"
            "工作台上的摆轮突然卡死，发条啪地弹开半圈。\n"
            "齿轮咬合的瞬间发出刺耳金属啸叫，警示灯在黄铜壳上骤然炸亮。\n"
            "屋里重新只剩下窗外电车驶过的余音。"
        ),
    },
    {
        "id": "icu_oscilloscope",
        "title": "监护仪逼近红线（冷铁·屏息悬疑）",
        "style": "cyber_monologue",
        "theme_id": "THEME_COLD_OSCILLOSCOPE",
        "text": (
            "手术灯下，监护仪的波形一格一格逼近红线。\n"
            "走廊里没有人走动，连鞋底摩擦声都消失了。\n"
            "指针悬在临界刻度上方迟迟不落，示波器底噪拉成一条笔直的冷线。\n"
            "护士轻轻呼出一口气，数值终于退回安全区。"
        ),
    },
    {
        "id": "overload_trip",
        "title": "差分机过载熔断（猩红·极繁快切）",
        "style": "cyber_monologue",
        "theme_id": "THEME_RED_TRIP",
        "text": (
            "自检定位到主轴扇区，穿孔带飞速走纸，游标逐格对齐。\n"
            "棘爪猛然锁死，传动轴在半圈处硬生生停住！\n"
            "警报真的响了，闸刀落下瞬间整条缆线抖出一串火花！\n"
            "备用阻尼缓慢接管，滚轴停稳，只留下一行冷冰冰的归档读数。"
        ),
    },
    {
        "id": "rain_station",
        "title": "暴雨末班车急刹（诗意·冷暖切换）",
        "style": "poetry",
        "theme_id": "THEME_COLD_OSCILLOSCOPE",
        "text": (
            "雨点斜着打在候车棚的玻璃上，越下越密。\n"
            "末班车没有停稳，反而在积水里猛地急刹甩尾。\n"
            "站台灯闪了两下，只剩几串水珠往下淌。\n"
            "空站台重新沉回夜色，铁轨尽头亮起一盏微弱的暖黄信号灯。"
        ),
    },
    {
        "id": "negation_contrast",
        "title": "否定语义压力测试（边界对照）",
        "style": "popular_science",
        "theme_id": "THEME_BRASS_ARCHIVE",
        "text": (
            "值夜人把耳朵贴在防火门上。\n"
            "警报没有响，他听见的只是楼上放回桌面的水杯。\n"
            "棘爪并未锁死，传动轴顺滑地走完了整圈。\n"
            "下一秒警报真的响了，门缝的光跟着一格一格熄灭。"
        ),
    },
]


def make_handler(service: CyberDirectorService):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            sys.stdout.write(f"[api] {self.address_string()} - {fmt % args}\n")
            sys.stdout.flush()

        def _send_json(self, status: int, payload: dict | list) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            self.wfile.write(raw)

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_GET(self) -> None:
            path = self.path.split("?")[0]
            if path == "/api/health":
                self._send_json(200, {"status": "ok", "model_size_mb": service.model_size_mb})
            elif path == "/api/controls":
                self._send_json(200, control_registry.catalogue())
            elif path == "/api/catalog":
                self._send_json(200, service.get_catalog())
            elif path == "/api/prefabs":
                self._send_json(200, service.get_prefabs_manifest())
            elif path == "/api/samples":
                self._send_json(200, {"samples": CURATED_SAMPLES})
            else:
                self._send_json(404, {"error": f"Unknown endpoint: {path}"})

        def do_POST(self) -> None:
            path = self.path.split("?")[0]
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if length < 0 or length > 1024 * 1024:
                self._send_json(413, {"error":"Body must not exceed 1 MiB"})
                return
            raw_body = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw_body.decode("utf-8"))
                if not isinstance(body,dict):
                    raise ValueError("Object required")
                json.dumps(body, allow_nan=False, ensure_ascii=False).encode("utf-8")
            except (ValueError, RecursionError) as e:
                self._send_json(400, {"error": f"Invalid JSON: {e}"})
                return

            if path == "/api/compose":
                self._send_json(200, scene_compiler.compose(service, body))
                return

            if path == "/api/validate":
                try:
                    config = scene_validate.options(service, body, validating=True)
                    scene_validate.validate(service, body["scene"], **config)
                    status = "preview_only" if body["scene"].get("preview_only") else "ok"
                    self._send_json(200, {"status": status, "diagnostics":[]})
                except scene_validate.Issue as exc:
                    self._send_json(200, scene_compiler.fail(exc))
                return

            if path == "/api/direct":
                text = str(body.get("text", "")).strip()
                if not text:
                    self._send_json(400, {"error": "text is required"})
                    return
                theme_id = str(body.get("theme_id", "THEME_BRASS_ARCHIVE"))
                curve_preset = str(body.get("curve_preset", "classic_arc"))
                weights = body.get("weights") if isinstance(body.get("weights"), dict) else None
                if weights and not all(type(v) in (int,float) and abs(v) <= 1000 for v in weights.values()):
                    self._send_json(400, {"error":"Invalid weights"})
                    return
                try:
                    result = service.direct(text, theme_id=theme_id, curve_preset=curve_preset, weights=weights)
                except PlanningBlocked as exc:
                    self._send_json(422, {"error":str(exc), "status":"blocked"})
                    return
                self._send_json(200, result)
                return

            if path == "/api/bridge/generate":
                if service.offline:
                    self._send_json(403, {"error":"Unavailable in offline mode"})
                    return
                raw_id = str(body.get("id", "")).strip()
                prompt = str(body.get("prompt", "")).strip()
                if not raw_id or not prompt:
                    self._send_json(400, {"error": "id and prompt are required"})
                    return
                safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", raw_id)[:48]
                if not BRIDGE_LOCK.acquire(blocking=False):
                    self._send_json(409, {"error": "Web Gemini Bridge is currently busy generating another asset."})
                    return
                try:
                    proc = subprocess.run(
                        ["node", str(BRIDGE_SCRIPT), "--id", safe_id, "--prompt", prompt, "--force"],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=150,
                    )
                    if proc.returncode != 0:
                        self._send_json(
                            502,
                            {
                                "error": "Web Gemini Bridge failed",
                                "stdout": proc.stdout[-1200:],
                                "stderr": proc.stderr[-1200:],
                            },
                        )
                        return
                    self._send_json(
                        200,
                        {
                            "status": "generated",
                            "id": safe_id,
                            "url": f"/prefabs/{safe_id}.png",
                            "manifest": service.get_prefabs_manifest(),
                            "log": proc.stdout[-800:],
                        },
                    )
                except subprocess.TimeoutExpired:
                    self._send_json(504, {"error": "Web Gemini Bridge timed out after 150s"})
                finally:
                    BRIDGE_LOCK.release()
                return

            self._send_json(404, {"error": f"Unknown endpoint: {path}"})

    return Handler


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--offline", action="store_true", help="Only load deterministic scene rules, no model dependencies")
    args = p.parse_args()

    print("[api] Initializing offline core2d rules..." if args.offline else "[api] Initializing BGE INT8 ONNX...")
    service = CyberDirectorService(offline=args.offline)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(service))
    print(f"[api] Listening on http://{args.host}:{args.port} (42 modules, {service.model_size_mb} MiB INT8 ONNX)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
