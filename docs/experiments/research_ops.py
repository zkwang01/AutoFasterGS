#!/usr/bin/env python3
"""
research_ops.py — CLI tool for managing FastGS experiments locally.

Usage (run from FastGS root directory):
    python docs/experiments/research_ops.py create --name my_exp --override "--iterations 20000" --desc "Test run"
    python docs/experiments/research_ops.py run --name my_exp [--gpu 0]
    python docs/experiments/research_ops.py run_parallel --names "exp1,exp2,exp3" --gpus "0,1,2,3,4,5,6,7"
    python docs/experiments/research_ops.py harvest --name my_exp
    python docs/experiments/research_ops.py harvest --all
    python docs/experiments/research_ops.py status
    python docs/experiments/research_ops.py summary
    python docs/experiments/research_ops.py apply_code --name my_exp --diff patch.diff
    python docs/experiments/research_ops.py revert_code --name my_exp
"""

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import time as _time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

REGISTRY_FILE = "docs/experiments/registry.jsonl"
RESULTS_FILE = "docs/experiments/results.tsv"
DIFFS_DIR = "docs/experiments/diffs"
LOGS_DIR = "docs/experiments/logs"

# Project root — all subprocess commands run from here
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

RESULTS_HEADER = [
    "name", "module", "status", "scene", "time_s", "psnr", "ssim", "lpips",
    "gaussian_count", "iterations", "speedup_ratio", "quality_pass",
]

# Quality floor thresholds (user-configured)
QUALITY_FLOOR = {
    "psnr": -0.3,    # dB below baseline
    "ssim": -0.01,   # below baseline
    "lpips": +0.01,  # above baseline
}

NUM_GPUS = 8  # total available GPUs

# ---------------------------------------------------------------------------
# Scene configs — two presets matching baseline.sh
#
# "big"  = densification_interval 100 (higher quality, more Gaussians)
# "base" = densification_interval 500 (budget mode, fewer Gaussians)
#
# The default preset for experiments is "big" (matching baseline.sh big section).
# ---------------------------------------------------------------------------

SCENE_CONFIGS_BIG = {
    "bicycle": {
        "path": "/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/bicycle",
        "images": "images",
        "args": "--densification_interval 100 --optimizer_type default --grad_abs_thresh 0.0008",
        "mult": "0.5",
    },
    "bonsai": {
        "path": "/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/bonsai",
        "images": "images",
        "args": "--densification_interval 100 --optimizer_type default --highfeature_lr 0.02 --grad_abs_thresh 0.0002",
        "mult": "0.5",
    },
    "room": {
        "path": "/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/room",
        "images": "images",
        "args": "--densification_interval 100 --optimizer_type default --highfeature_lr 0.02 --grad_abs_thresh 0.0004",
        "mult": "0.7",
    },
}

SCENE_CONFIGS_BASE = {
    "bicycle": {
        "path": "/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/bicycle",
        "images": "images",
        "args": "--densification_interval 500 --optimizer_type default --grad_abs_thresh 0.0012",
        "mult": "0.5",
    },
    "bonsai": {
        "path": "/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/bonsai",
        "images": "images",
        "args": "--densification_interval 500 --optimizer_type default --highfeature_lr 0.02 --grad_abs_thresh 0.0006",
        "mult": "0.5",
    },
    "room": {
        "path": "/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/room",
        "images": "images",
        "args": "--densification_interval 500 --optimizer_type default --highfeature_lr 0.02 --grad_abs_thresh 0.0004",
        "mult": "0.7",
    },
}

# Default: use "big" preset (matching baseline.sh primary section)
SCENE_CONFIGS = SCENE_CONFIGS_BIG

def _get_scene_config(scene: str, preset: str = "big") -> dict:
    """Get scene config by name. Falls back across presets."""
    if preset == "big" and scene in SCENE_CONFIGS_BIG:
        return SCENE_CONFIGS_BIG[scene]
    if preset == "base" and scene in SCENE_CONFIGS_BASE:
        return SCENE_CONFIGS_BASE[scene]
    # fallback: try big then base
    if scene in SCENE_CONFIGS_BIG:
        return SCENE_CONFIGS_BIG[scene]
    if scene in SCENE_CONFIGS_BASE:
        return SCENE_CONFIGS_BASE[scene]
    return None

ALL_KNOWN_SCENES = sorted(set(list(SCENE_CONFIGS_BIG.keys()) + list(SCENE_CONFIGS_BASE.keys())))

# ---------------------------------------------------------------------------
# Helpers — registry I/O
# ---------------------------------------------------------------------------

def _ensure_dirs():
    for d in [os.path.dirname(REGISTRY_FILE), DIFFS_DIR, LOGS_DIR]:
        os.makedirs(os.path.join(PROJECT_ROOT, d), exist_ok=True)

def _abs(path):
    """Return absolute path relative to PROJECT_ROOT."""
    if os.path.isabs(path):
        return path
    return os.path.join(PROJECT_ROOT, path)

def _read_registry() -> list:
    p = _abs(REGISTRY_FILE)
    if not os.path.exists(p):
        return []
    records = []
    with open(p, "r") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records

def _write_registry(records: list):
    _ensure_dirs()
    p = _abs(REGISTRY_FILE)
    with open(p, "w") as f:
        for rec in records:
            f.write(json.dumps(rec) + "\n")

def _find_record(records: list, name: str):
    for rec in records:
        if rec["name"] == name:
            return rec
    return None

def _update_record(name: str, updates: dict):
    records = _read_registry()
    for rec in records:
        if rec["name"] == name:
            rec.update(updates)
            break
    _write_registry(records)

# ---------------------------------------------------------------------------
# Helpers — results TSV I/O
# ---------------------------------------------------------------------------

def _read_results() -> list:
    p = _abs(RESULTS_FILE)
    if not os.path.exists(p):
        return []
    with open(p, "r", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        return list(reader)

def _append_results(rows: list):
    _ensure_dirs()
    p = _abs(RESULTS_FILE)
    write_header = not os.path.exists(p) or os.path.getsize(p) == 0
    with open(p, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=RESULTS_HEADER, delimiter="\t")
        if write_header:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)

# ---------------------------------------------------------------------------
# Helpers — parsing
# ---------------------------------------------------------------------------

def _parse_iterations(override: str, default: int = 30000) -> int:
    m = re.search(r"--iterations\s+(\d+)", override)
    return int(m.group(1)) if m else default

def _parse_log(log_path: str):
    time_s = None
    gauss_count = None
    if not os.path.exists(log_path):
        return time_s, gauss_count
    with open(log_path, "r") as f:
        text = f.read()
    # Match "Training time: 263.466" with optional timestamp suffix like " [20/03 04:24:21]"
    m = re.search(r"Training time:\s*([\d.]+)", text)
    if m:
        time_s = float(m.group(1))
    m = re.search(r"Gaussian number:\s*(\d+)", text)
    if m:
        gauss_count = int(m.group(1))
    return time_s, gauss_count

def _parse_results_json(json_path: str, iterations: int):
    if not os.path.exists(json_path):
        print(f"  [WARN] results.json not found: {json_path}")
        return None
    with open(json_path, "r") as f:
        data = json.load(f)
    # Handle two formats:
    # Format 1: {"ours_30000": {"SSIM": ..., "PSNR": ..., "LPIPS": ...}}
    # Format 2: {"output/exp/scene": {"ours_30000": {"SSIM": ..., ...}}}
    iter_key = f"ours_{iterations}"
    if iter_key in data:
        val = data[iter_key]
        if isinstance(val, dict) and "PSNR" in val:
            return {"psnr": val["PSNR"], "ssim": val["SSIM"], "lpips": val["LPIPS"]}
    # Try nested format
    first_key = next(iter(data))
    inner = data[first_key]
    if isinstance(inner, dict):
        if iter_key in inner:
            metrics = inner[iter_key]
        else:
            # Use first available key
            iter_key = next(iter(inner))
            metrics = inner[iter_key]
            print(f"  [INFO] Expected key 'ours_{iterations}', using '{iter_key}' instead")
        if isinstance(metrics, dict) and "PSNR" in metrics:
            return {"psnr": metrics["PSNR"], "ssim": metrics["SSIM"], "lpips": metrics["LPIPS"]}
    print(f"  [WARN] Could not parse results.json format: {json_path}")
    return None

def _get_baseline_for_scene(scene: str):
    rows = _read_results()
    for row in rows:
        if row.get("name") == "baseline" and row.get("scene") == scene:
            return row
    return None

def _check_quality_pass(metrics: dict, baseline) -> bool:
    if baseline is None:
        return True
    b_psnr = float(baseline["psnr"])
    b_ssim = float(baseline["ssim"])
    b_lpips = float(baseline["lpips"])
    e_psnr = float(metrics["psnr"])
    e_ssim = float(metrics["ssim"])
    e_lpips = float(metrics["lpips"])
    return (
        e_psnr >= b_psnr + QUALITY_FLOOR["psnr"]
        and e_ssim >= b_ssim + QUALITY_FLOOR["ssim"]
        and e_lpips <= b_lpips + QUALITY_FLOOR["lpips"]
    )

def _compute_speedup(time_s, baseline) -> float:
    if baseline is None or time_s is None:
        return 1.0
    b_time = float(baseline["time_s"])
    if time_s <= 0:
        return 1.0
    return b_time / time_s

# ---------------------------------------------------------------------------
# Core: run a single (experiment, scene) on a specific GPU
# ---------------------------------------------------------------------------

def _run_single_scene(exp_name: str, scene: str, override: str, iterations: int,
                       gpu: int, preset: str = "big") -> dict:
    """
    Run train + render + metrics for one (experiment, scene) on one GPU.
    Returns a result dict with status info.
    """
    cfg = _get_scene_config(scene, preset)
    if cfg is None:
        return {"scene": scene, "ok": False, "error": f"Unknown scene '{scene}'"}

    scene_path = cfg["path"]
    images = cfg["images"]
    scene_args = cfg["args"]
    mult = cfg["mult"]
    model_path = f"output/{exp_name}/{scene}"
    log_path = os.path.join(LOGS_DIR, f"{exp_name}_{scene}.log")

    env = os.environ.copy()
    env["CUDA_VISIBLE_DEVICES"] = str(gpu)

    # ---- Train ----
    # Key: --save_iterations only at final iter (no intermediate saves)
    #      --test_iterations -1 (disable mid-training evaluation)
    #      training_report is already commented out in train.py, so test_iterations
    #      only affects saving; setting to -1 ensures no match.
    train_cmd = ["python", "train.py", "-s", scene_path]
    if images:
        train_cmd += ["-i", images]
    train_cmd += [
        "-m", model_path,
        "--eval",
        "--test_iterations", str(iterations),     # only test at final iter
        "--save_iterations", str(iterations),      # only save at final iter (no 3k/10k)
        "--checkpoint_iterations", str(iterations), # only checkpoint at final iter
    ]
    train_cmd += scene_args.split()
    if override.strip():
        train_cmd += override.strip().split()

    os.makedirs(os.path.join(PROJECT_ROOT, os.path.dirname(log_path)), exist_ok=True)
    abs_log_path = os.path.join(PROJECT_ROOT, log_path)
    print(f"  [GPU {gpu}] [{scene}] Training ... ({iterations} iters)")

    with open(abs_log_path, "w") as log_f:
        result = subprocess.run(train_cmd, stdout=log_f, stderr=subprocess.STDOUT, env=env, cwd=PROJECT_ROOT)
    if result.returncode != 0:
        return {"scene": scene, "ok": False, "error": f"Training failed (exit {result.returncode}), see {log_path}"}

    # ---- Render ----
    # Extract --mult from override if present, otherwise use scene config default
    render_mult = mult  # scene config default
    mult_match = re.search(r"--mult\s+([\d.]+)", override)
    if mult_match:
        render_mult = mult_match.group(1)
    render_cmd = [
        "python", "render.py",
        "-m", model_path,
        "--skip_train",
        "--iteration", str(iterations),
        "--mult", render_mult,
        "--quiet",
    ]
    print(f"  [GPU {gpu}] [{scene}] Rendering ...")
    result = subprocess.run(render_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=PROJECT_ROOT)
    if result.returncode != 0:
        return {"scene": scene, "ok": False, "error": f"Rendering failed (exit {result.returncode})"}

    # ---- Metrics ----
    metrics_cmd = ["python", "metrics.py", "-m", model_path]
    print(f"  [GPU {gpu}] [{scene}] Metrics ...")
    result = subprocess.run(metrics_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=PROJECT_ROOT)
    if result.returncode != 0:
        return {"scene": scene, "ok": False, "error": f"Metrics failed (exit {result.returncode})"}

    print(f"  [GPU {gpu}] [{scene}] Done ✓")
    return {"scene": scene, "ok": True, "error": None}


# ---------------------------------------------------------------------------
# Subcommand: create
# ---------------------------------------------------------------------------

def cmd_create(args):
    _ensure_dirs()
    records = _read_registry()

    if _find_record(records, args.name):
        print(f"[ERROR] Experiment '{args.name}' already exists in registry.")
        sys.exit(1)

    scenes = [s.strip() for s in args.scenes.split(",") if s.strip()]
    for s in scenes:
        if _get_scene_config(s, args.preset) is None:
            print(f"[ERROR] Unknown scene '{s}'. Valid: {ALL_KNOWN_SCENES}")
            sys.exit(1)

    record = {
        "name": args.name,
        "parent": args.parent,
        "module": args.module,
        "override": args.override,
        "method": args.method,
        "preset": args.preset,
        "scenes": scenes,
        "status": "planned",
        "created": datetime.now().isoformat(timespec="seconds"),
        "desc": args.desc or "",
        "retry_count": 0,
        "code_diff": args.code_diff,
    }

    with open(_abs(REGISTRY_FILE), "a") as f:
        f.write(json.dumps(record) + "\n")

    print(f"[OK] Created experiment '{args.name}' (preset={args.preset})")
    print(f"     Scenes:   {', '.join(scenes)}")
    print(f"     Override: {args.override or '(none)'}")


# ---------------------------------------------------------------------------
# Subcommand: run  (single experiment, optionally on specific GPU)
# ---------------------------------------------------------------------------

def cmd_run(args):
    records = _read_registry()
    rec = _find_record(records, args.name)
    if rec is None:
        print(f"[ERROR] Experiment '{args.name}' not found in registry.")
        sys.exit(1)

    override = rec.get("override", "")
    iterations = _parse_iterations(override)
    scenes = rec["scenes"]
    preset = rec.get("preset", "big")
    gpu = args.gpu

    _update_record(args.name, {"status": "running"})
    print(f"[RUN] Experiment '{args.name}' — {len(scenes)} scene(s), {iterations} iters, GPU {gpu}, preset={preset}")

    had_error = False
    for scene in scenes:
        result = _run_single_scene(args.name, scene, override, iterations, gpu, preset)
        if not result["ok"]:
            print(f"  [ERROR] {result['error']}")
            had_error = True

    if had_error:
        _update_record(args.name, {"status": "harvest_err"})
        print(f"[WARN] '{args.name}' finished with errors → harvest_err")
    else:
        _update_record(args.name, {"status": "finished"})
        print(f"[OK] '{args.name}' completed → finished")


# ---------------------------------------------------------------------------
# Subcommand: run_parallel  (multiple experiments across 8 GPUs)
# ---------------------------------------------------------------------------

def _worker_run_scene(task: dict) -> dict:
    """Worker function for parallel execution. Each task = one (exp, scene, gpu)."""
    return _run_single_scene(
        task["exp_name"], task["scene"], task["override"],
        task["iterations"], task["gpu"], task["preset"],
    )

def _run_code_change_serial(rec: dict, gpus: list):
    """Run a code_change (Module M) experiment SERIALLY with code isolation.

    Strategy: apply patch → run all scenes (can use multi-GPU for scenes) → revert.
    Must NOT overlap with any other code_change experiment.
    """
    name = rec["name"]
    diff_path = rec.get("code_diff")
    if diff_path:
        diff_path = _abs(diff_path)  # resolve relative to PROJECT_ROOT
    override = rec.get("override", "")
    iterations = _parse_iterations(override)
    preset = rec.get("preset", "big")
    scenes = rec["scenes"]

    print(f"\n[CODE_CHANGE] {name} — serial execution (code isolation required)")

    # Step 1: Apply code patch
    if diff_path and os.path.exists(diff_path):
        print(f"  Applying patch: {diff_path}")
        result = subprocess.run(["git", "apply", diff_path], capture_output=True, text=True, cwd=PROJECT_ROOT)
        if result.returncode != 0:
            print(f"  [ERROR] git apply failed: {result.stderr}")
            _update_record(name, {"status": "harvest_err"})
            return
    else:
        print(f"  [WARN] No diff file for code_change experiment, running with current code")

    # Step 2: Run all scenes (parallel across GPUs for speed)
    _update_record(name, {"status": "running"})
    tasks = []
    for i, scene in enumerate(scenes):
        tasks.append({
            "exp_name": name, "scene": scene, "override": override,
            "iterations": iterations, "preset": preset,
            "gpu": gpus[i % len(gpus)],
        })

    had_error = False
    with ProcessPoolExecutor(max_workers=min(len(gpus), len(tasks))) as pool:
        futures = {pool.submit(_worker_run_scene, t): t for t in tasks}
        for future in as_completed(futures):
            r = future.result()
            if not r["ok"]:
                print(f"  [ERROR] {name}/{r['scene']}: {r['error']}")
                had_error = True

    # Step 3: ALWAYS revert code, even if experiment failed
    if diff_path and os.path.exists(diff_path):
        print(f"  Reverting patch: {diff_path}")
        result = subprocess.run(["git", "apply", "--reverse", diff_path], capture_output=True, text=True, cwd=PROJECT_ROOT)
        if result.returncode != 0:
            print(f"  [WARN] git apply --reverse failed: {result.stderr}")
            print(f"  [WARN] Manual revert may be needed!")

    if had_error:
        _update_record(name, {"status": "harvest_err"})
    else:
        _update_record(name, {"status": "finished"})
        print(f"  [OK] {name} completed")


def cmd_run_parallel(args):
    """Run multiple experiments in parallel across GPUs.

    Safety rules:
    - CLI experiments (method=cli): fully parallel, each (exp,scene) on a different GPU
    - code_change experiments (method=code_change): run SERIALLY, one at a time,
      with apply_code → run (multi-GPU for scenes) → revert_code isolation.
      This prevents source code conflicts between concurrent code_change experiments.
    """
    records = _read_registry()

    if args.names:
        names = [n.strip() for n in args.names.split(",") if n.strip()]
    elif args.all_planned:
        names = [r["name"] for r in records if r["status"] == "planned"]
    else:
        print("[ERROR] Provide --names or --all-planned")
        sys.exit(1)

    if not names:
        print("[INFO] No experiments to run.")
        return

    gpus = [int(g.strip()) for g in args.gpus.split(",")]

    # Split into CLI (parallelizable) and code_change (must be serial)
    cli_names = []
    code_change_recs = []
    for name in names:
        rec = _find_record(records, name)
        if rec is None:
            print(f"  [WARN] '{name}' not found, skipping.")
            continue
        if rec.get("method") == "code_change":
            code_change_recs.append(rec)
        else:
            cli_names.append(name)

    print(f"[PARALLEL] {len(cli_names)} CLI experiment(s) (parallel) + {len(code_change_recs)} code_change (serial)")
    print(f"           GPUs: {gpus}")

    # ---- Phase 1: Run all CLI experiments in parallel ----
    if cli_names:
        print(f"\n{'='*60}")
        print(f"Phase 1: {len(cli_names)} CLI experiments in parallel")
        print(f"{'='*60}")

        tasks = []
        for name in cli_names:
            rec = _find_record(records, name)
            override = rec.get("override", "")
            iterations = _parse_iterations(override)
            preset = rec.get("preset", "big")
            _update_record(name, {"status": "running"})
            for scene in rec["scenes"]:
                tasks.append({
                    "exp_name": name, "scene": scene, "override": override,
                    "iterations": iterations, "preset": preset, "gpu": -1,
                })

        for i, task in enumerate(tasks):
            task["gpu"] = gpus[i % len(gpus)]

        print(f"  {len(tasks)} total tasks across {len(gpus)} GPUs")
        for t in tasks:
            print(f"    GPU {t['gpu']}: {t['exp_name']}/{t['scene']}")

        results_map = {}
        with ProcessPoolExecutor(max_workers=len(gpus)) as pool:
            futures = {pool.submit(_worker_run_scene, t): t for t in tasks}
            for future in as_completed(futures):
                task = futures[future]
                r = future.result()
                results_map.setdefault(task["exp_name"], []).append(r)

        for name in cli_names:
            scene_results = results_map.get(name, [])
            had_error = any(not r["ok"] for r in scene_results)
            if had_error:
                _update_record(name, {"status": "harvest_err"})
                for r in scene_results:
                    if not r["ok"]:
                        print(f"  [ERROR] {name}/{r['scene']}: {r['error']}")
            else:
                _update_record(name, {"status": "finished"})

    # ---- Phase 2: Run code_change experiments one by one ----
    if code_change_recs:
        print(f"\n{'='*60}")
        print(f"Phase 2: {len(code_change_recs)} code_change experiments (serial, with code isolation)")
        print(f"{'='*60}")

        for rec in code_change_recs:
            _run_code_change_serial(rec, gpus)

    # ---- Summary ----
    all_names = cli_names + [r["name"] for r in code_change_recs]
    ok_count = sum(1 for n in all_names if (_find_record(_read_registry(), n) or {}).get("status") == "finished")
    print(f"\n[PARALLEL] Done: {ok_count}/{len(all_names)} experiments succeeded")


# ---------------------------------------------------------------------------
# Subcommand: harvest
# ---------------------------------------------------------------------------

def cmd_harvest(args):
    records = _read_registry()

    if args.all:
        targets = [r for r in records if r["status"] == "finished"]
        if not targets:
            print("[INFO] No experiments with status='finished' to harvest.")
            return
        print(f"[HARVEST] Harvesting {len(targets)} finished experiment(s).")
    else:
        if not args.name:
            print("[ERROR] Provide --name or --all.")
            sys.exit(1)
        rec = _find_record(records, args.name)
        if rec is None:
            print(f"[ERROR] Experiment '{args.name}' not found.")
            sys.exit(1)
        targets = [rec]

    for rec in targets:
        name = rec["name"]
        module = rec.get("module", "")
        override = rec.get("override", "")
        iterations = _parse_iterations(override)
        scenes = rec["scenes"]

        print(f"\n[HARVEST] {name} ({len(scenes)} scenes)")
        new_rows = []

        for scene in scenes:
            log_path = _abs(os.path.join(LOGS_DIR, f"{name}_{scene}.log"))
            model_path = _abs(f"output/{name}/{scene}")
            results_json_path = os.path.join(model_path, "results.json")

            time_s, gauss_count = _parse_log(log_path)
            metrics = _parse_results_json(results_json_path, iterations)

            if metrics is None:
                print(f"  [{scene}] Could not parse results.json — skipping.")
                continue

            baseline = _get_baseline_for_scene(scene)
            quality_pass = _check_quality_pass(metrics, baseline)
            speedup = _compute_speedup(time_s, baseline)

            row = {
                "name": name,
                "module": module,
                "status": "analyzed",
                "scene": scene,
                "time_s": f"{time_s:.2f}" if time_s is not None else "",
                "psnr": f"{metrics['psnr']:.4f}" if metrics["psnr"] is not None else "",
                "ssim": f"{metrics['ssim']:.6f}" if metrics["ssim"] is not None else "",
                "lpips": f"{metrics['lpips']:.6f}" if metrics["lpips"] is not None else "",
                "gaussian_count": str(gauss_count) if gauss_count is not None else "",
                "iterations": str(iterations),
                "speedup_ratio": f"{speedup:.4f}",
                "quality_pass": str(quality_pass),
            }
            new_rows.append(row)

            qp_str = "PASS" if quality_pass else "FAIL"
            print(
                f"  [{scene}] PSNR={row['psnr']}  SSIM={row['ssim']}  "
                f"LPIPS={row['lpips']}  time={row['time_s']}s  "
                f"speedup={row['speedup_ratio']}x  quality={qp_str}"
            )

        if new_rows:
            _append_results(new_rows)
            _update_record(name, {"status": "analyzed"})
            print(f"  [OK] {len(new_rows)} row(s) written to {RESULTS_FILE}")
        else:
            print(f"  [WARN] No results harvested for '{name}'.")


# ---------------------------------------------------------------------------
# Subcommand: status
# ---------------------------------------------------------------------------

def cmd_status(args):
    records = _read_registry()
    if not records:
        print("[INFO] No experiments registered yet.")
        return

    col_name = max(max(len(r["name"]) for r in records), 4)
    col_mod = max(max((len(r.get("module", "")) for r in records), default=1), 6)
    col_status = max(max((len(r.get("status", "")) for r in records), default=1), 8)
    col_parent = max(max((len(r.get("parent", "")) for r in records), default=1), 6)

    header = f"{'Name':<{col_name}}  {'Module':<{col_mod}}  {'Status':<{col_status}}  {'Parent':<{col_parent}}  {'Preset':<6}  Scenes"
    sep = "-" * len(header)
    print(sep)
    print(header)
    print(sep)
    for rec in records:
        scenes_str = ",".join(rec.get("scenes", []))
        print(
            f"{rec['name']:<{col_name}}  {rec.get('module',''):<{col_mod}}  "
            f"{rec.get('status',''):<{col_status}}  {rec.get('parent',''):<{col_parent}}  "
            f"{rec.get('preset','big'):<6}  {scenes_str}"
        )
    print(sep)
    print(f"Total: {len(records)} experiment(s)")


# ---------------------------------------------------------------------------
# Subcommand: summary
# ---------------------------------------------------------------------------

def cmd_summary(args):
    rows = _read_results()
    if not rows:
        print("[INFO] No results in results.tsv yet.")
        return

    groups = {}
    for row in rows:
        groups.setdefault(row["name"], []).append(row)

    summaries = []
    for name, scene_rows in groups.items():
        n = len(scene_rows)
        psnrs, ssims, lpipses, speedups, times = [], [], [], [], []
        all_pass = True
        for r in scene_rows:
            for lst, key in [(psnrs, "psnr"), (ssims, "ssim"), (lpipses, "lpips"),
                             (speedups, "speedup_ratio"), (times, "time_s")]:
                val = r.get(key, "")
                if val:
                    lst.append(float(val))
            if r.get("quality_pass") != "True":
                all_pass = False

        mean = lambda xs: sum(xs) / len(xs) if xs else 0.0
        summaries.append({
            "name": name, "scenes": n,
            "mean_psnr": mean(psnrs), "mean_ssim": mean(ssims),
            "mean_lpips": mean(lpipses), "mean_speedup": mean(speedups),
            "mean_time": mean(times), "all_quality_pass": all_pass,
        })

    summaries.sort(key=lambda s: (s["all_quality_pass"], s["mean_speedup"]), reverse=True)

    # Pareto frontier
    pareto_set = set()
    for i, si in enumerate(summaries):
        dominated = False
        for j, sj in enumerate(summaries):
            if i == j:
                continue
            if (sj["mean_speedup"] >= si["mean_speedup"] and sj["mean_psnr"] >= si["mean_psnr"]
                    and (sj["mean_speedup"] > si["mean_speedup"] or sj["mean_psnr"] > si["mean_psnr"])):
                dominated = True
                break
        if not dominated:
            pareto_set.add(si["name"])

    print("=" * 110)
    print("EXPERIMENT LEADERBOARD")
    print("=" * 110)
    header = f"{'Name':<22} {'#Sc':>3} {'PSNR':>8} {'SSIM':>8} {'LPIPS':>8} {'Time':>8} {'Speedup':>8} {'QPass':>5} {'Pareto':>6}"
    print(header)
    print("-" * 110)
    for s in summaries:
        qp = "YES" if s["all_quality_pass"] else "no"
        p = "*" if s["name"] in pareto_set else ""
        t = f"{s['mean_time']:.1f}" if s["mean_time"] > 0 else "-"
        print(
            f"{s['name']:<22} {s['scenes']:>3} {s['mean_psnr']:>8.4f} "
            f"{s['mean_ssim']:>8.6f} {s['mean_lpips']:>8.6f} "
            f"{t:>8} {s['mean_speedup']:>8.4f} {qp:>5} {p:>6}"
        )
    print("=" * 110)
    if pareto_set:
        print(f"\nPareto frontier: {', '.join(sorted(pareto_set))}")


# ---------------------------------------------------------------------------
# Subcommand: apply_code / revert_code
# ---------------------------------------------------------------------------

def cmd_apply_code(args):
    records = _read_registry()
    rec = _find_record(records, args.name)
    if rec is None:
        print(f"[ERROR] Experiment '{args.name}' not found.")
        sys.exit(1)
    if not os.path.exists(args.diff):
        print(f"[ERROR] Diff file not found: {args.diff}")
        sys.exit(1)
    _ensure_dirs()
    patch_dest = _abs(os.path.join(DIFFS_DIR, f"{args.name}.patch"))
    shutil.copy2(args.diff, patch_dest)
    result = subprocess.run(["git", "apply", args.diff], capture_output=True, text=True, cwd=PROJECT_ROOT)
    if result.returncode != 0:
        print(f"[ERROR] git apply failed:\n{result.stderr}")
        sys.exit(1)
    _update_record(args.name, {"code_diff": patch_dest})
    print(f"[OK] Applied patch for '{args.name}'.")

def cmd_revert_code(args):
    records = _read_registry()
    rec = _find_record(records, args.name)
    if rec is None:
        print(f"[ERROR] Experiment '{args.name}' not found.")
        sys.exit(1)
    diff_path = rec.get("code_diff")
    if diff_path:
        diff_path = _abs(diff_path)
    if not diff_path or not os.path.exists(diff_path):
        print(f"[ERROR] No patch found for '{args.name}'.")
        sys.exit(1)
    result = subprocess.run(["git", "apply", "--reverse", diff_path], capture_output=True, text=True, cwd=PROJECT_ROOT)
    if result.returncode != 0:
        print(f"[ERROR] git apply --reverse failed:\n{result.stderr}")
        sys.exit(1)
    print(f"[OK] Reverted patch for '{args.name}'.")


# ---------------------------------------------------------------------------
# Argument parser
# ---------------------------------------------------------------------------

def build_parser():
    parser = argparse.ArgumentParser(prog="research_ops", description="FastGS experiment manager.")
    sub = parser.add_subparsers(dest="command", required=True)

    # create
    p = sub.add_parser("create", help="Register a new experiment")
    p.add_argument("--name", required=True)
    p.add_argument("--parent", default="none")
    p.add_argument("--override", default="", help="CLI override args for train.py")
    p.add_argument("--scenes", default="bicycle,bonsai,truck")
    p.add_argument("--preset", default="big", choices=["big", "base"], help="Scene config preset (default: big)")
    p.add_argument("--module", default="H")
    p.add_argument("--method", default="cli")
    p.add_argument("--desc", default="")
    p.add_argument("--code-diff", default=None)
    p.set_defaults(func=cmd_create)

    # run (single experiment, single GPU)
    p = sub.add_parser("run", help="Run one experiment (train+render+metrics)")
    p.add_argument("--name", required=True)
    p.add_argument("--gpu", type=int, default=0, help="GPU id (default: 0)")
    p.set_defaults(func=cmd_run)

    # run_parallel (multiple experiments, multi-GPU)
    p = sub.add_parser("run_parallel", help="Run experiments in parallel across GPUs")
    p.add_argument("--names", default=None, help="Comma-separated experiment names")
    p.add_argument("--all-planned", action="store_true", help="Run all planned experiments")
    p.add_argument("--gpus", default="0,1,2,3,4,5,6,7", help="Comma-separated GPU ids (default: 0-7)")
    p.set_defaults(func=cmd_run_parallel)

    # harvest
    p = sub.add_parser("harvest", help="Harvest metrics from finished experiments")
    p.add_argument("--name", default=None)
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=cmd_harvest)

    # status
    p = sub.add_parser("status", help="Show experiment status table")
    p.set_defaults(func=cmd_status)

    # summary
    p = sub.add_parser("summary", help="Leaderboard + Pareto frontier")
    p.set_defaults(func=cmd_summary)

    # apply_code
    p = sub.add_parser("apply_code", help="Apply a code patch")
    p.add_argument("--name", required=True)
    p.add_argument("--diff", required=True)
    p.set_defaults(func=cmd_apply_code)

    # revert_code
    p = sub.add_parser("revert_code", help="Revert a code patch")
    p.add_argument("--name", required=True)
    p.set_defaults(func=cmd_revert_code)

    return parser

def main():
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()
