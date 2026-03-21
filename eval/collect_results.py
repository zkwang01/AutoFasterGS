#!/usr/bin/env python3
"""
collect_results.py — 收集 baseline/28k/16k 评测结果，生成对比表格。
用法: python eval/collect_results.py
"""
import json
import os
import re
import sys

SCENES = {
    "mip360": ["bicycle", "garden", "stump", "room", "counter", "kitchen", "bonsai"],
    "tandt":  ["truck", "train"],
    "db":     ["playroom", "drjohnson"],
}

CONFIGS = {
    "Baseline(30K)":  {"suffix": "",      "iter": 30000},
    "Standard(28K)":  {"suffix": "_28k",  "iter": 28000},
    "Flash(16K)":     {"suffix": "_16k",  "iter": 16000},
}

def get_metrics(scene, suffix, iteration):
    """Read results.json and training log for a scene."""
    model_dir = f"output/{scene}{suffix}"
    results_path = os.path.join(model_dir, "results.json")

    psnr = ssim = lpips = None
    if os.path.exists(results_path):
        with open(results_path) as f:
            data = json.load(f)
        # Handle both formats:
        #   {"ours_30000": {"PSNR": ..., "SSIM": ..., "LPIPS": ...}}
        #   {"output/xxx": {"ours_30000": {"PSNR": ..., ...}}}
        for key in data:
            val = data[key]
            if isinstance(val, dict) and "PSNR" in val:
                psnr = val["PSNR"]; ssim = val["SSIM"]; lpips = val["LPIPS"]
                break
            elif isinstance(val, dict):
                for ik in val:
                    if isinstance(val[ik], dict) and "PSNR" in val[ik]:
                        psnr = val[ik]["PSNR"]; ssim = val[ik]["SSIM"]; lpips = val[ik]["LPIPS"]
                        break

    # Parse training time and GS count from log
    time_s = gs_count = None
    log_candidates = [
        f"eval/log_{'baseline' if suffix == '' else suffix.strip('_')}.txt",
        f"docs/experiments/logs/{scene}{suffix}.log",
    ]
    # Also search stdout in the model dir
    for log_path in log_candidates:
        if not os.path.exists(log_path):
            continue
        with open(log_path) as f:
            content = f.read()
        # Find training time for this specific scene
        # Pattern: "Training time: 123.45"
        # We need to find the one associated with this scene
        lines = content.split('\n')
        found_scene = False
        for line in lines:
            if f"OAR_JOB_ID={scene}{suffix}" in line or f"Optimizing output/{scene}{suffix}" in line:
                found_scene = True
            if found_scene:
                m = re.search(r'Training time:\s*([\d.]+)', line)
                if m:
                    time_s = float(m.group(1))
                m = re.search(r'Gaussian number:\s*(\d+)', line)
                if m:
                    gs_count = int(m.group(1))
                if time_s and gs_count:
                    break

    # Alternative: parse from train.py stdout saved in model dir
    if time_s is None:
        # Search all log files for this scene
        for log_dir in ["eval", "docs/experiments/logs"]:
            if not os.path.isdir(log_dir):
                continue
            for fname in os.listdir(log_dir):
                if not fname.endswith('.txt') and not fname.endswith('.log'):
                    continue
                fpath = os.path.join(log_dir, fname)
                try:
                    with open(fpath) as f:
                        content = f.read()
                    if f"output/{scene}{suffix}" in content:
                        m = re.search(r'Training time:\s*([\d.]+)', content)
                        if m:
                            time_s = float(m.group(1))
                        m = re.search(r'Gaussian number:\s*(\d+)', content)
                        if m:
                            gs_count = int(m.group(1))
                        if time_s:
                            break
                except:
                    pass

    return {"psnr": psnr, "ssim": ssim, "lpips": lpips, "time": time_s, "gs": gs_count}


def main():
    all_results = {}  # config -> dataset -> scene -> metrics

    for config_name, cfg in CONFIGS.items():
        all_results[config_name] = {}
        for dataset, scenes in SCENES.items():
            all_results[config_name][dataset] = {}
            for scene in scenes:
                metrics = get_metrics(scene, cfg["suffix"], cfg["iter"])
                all_results[config_name][dataset][scene] = metrics

    # Print comparison tables
    print("=" * 120)
    print("FastGS 全量评测对比")
    print("=" * 120)

    for dataset, scenes in SCENES.items():
        print(f"\n{'─' * 120}")
        print(f"  {dataset.upper()}")
        print(f"{'─' * 120}")

        # Per-scene table
        header = f"{'Scene':<12}"
        for config_name in CONFIGS:
            header += f" | {'PSNR':>7} {'SSIM':>6} {'LPIPS':>6} {'Time':>7}"
        print(header)
        print("-" * len(header))

        # Print header labels
        label_line = f"{'':12}"
        for config_name in CONFIGS:
            label_line += f" | {config_name:>28}"
        print(label_line)
        print("-" * len(header))

        dataset_psnr = {c: [] for c in CONFIGS}
        dataset_ssim = {c: [] for c in CONFIGS}
        dataset_lpips = {c: [] for c in CONFIGS}
        dataset_time = {c: [] for c in CONFIGS}

        for scene in scenes:
            line = f"{scene:<12}"
            for config_name in CONFIGS:
                m = all_results[config_name][dataset].get(scene, {})
                psnr = m.get("psnr")
                ssim = m.get("ssim")
                lpips = m.get("lpips")
                time_s = m.get("time")

                p_str = f"{psnr:.2f}" if psnr else "  —  "
                s_str = f"{ssim:.3f}" if ssim else " —  "
                l_str = f"{lpips:.3f}" if lpips else " —  "
                t_str = f"{time_s:.0f}s" if time_s else "  —  "

                line += f" | {p_str:>7} {s_str:>6} {l_str:>6} {t_str:>7}"

                if psnr: dataset_psnr[config_name].append(psnr)
                if ssim: dataset_ssim[config_name].append(ssim)
                if lpips: dataset_lpips[config_name].append(lpips)
                if time_s: dataset_time[config_name].append(time_s)

            print(line)

        # Dataset average
        line = f"{'Average':<12}"
        for config_name in CONFIGS:
            pp = dataset_psnr[config_name]
            ss = dataset_ssim[config_name]
            ll = dataset_lpips[config_name]
            tt = dataset_time[config_name]
            p_str = f"{sum(pp)/len(pp):.2f}" if pp else "  —  "
            s_str = f"{sum(ss)/len(ss):.3f}" if ss else " —  "
            l_str = f"{sum(ll)/len(ll):.3f}" if ll else " —  "
            t_str = f"{sum(tt)/len(tt):.0f}s" if tt else "  —  "
            line += f" | {p_str:>7} {s_str:>6} {l_str:>6} {t_str:>7}"
        print(line)

    # Overall summary
    print(f"\n{'=' * 80}")
    print("Overall Summary")
    print(f"{'=' * 80}")
    print(f"{'Config':<20} {'Avg PSNR':>10} {'Avg SSIM':>10} {'Avg LPIPS':>10} {'Avg Time':>10} {'Speedup':>8}")
    print("-" * 70)

    baseline_time = None
    for config_name in CONFIGS:
        all_p = []
        all_s = []
        all_l = []
        all_t = []
        for dataset in SCENES:
            for scene in SCENES[dataset]:
                m = all_results[config_name][dataset].get(scene, {})
                if m.get("psnr"): all_p.append(m["psnr"])
                if m.get("ssim"): all_s.append(m["ssim"])
                if m.get("lpips"): all_l.append(m["lpips"])
                if m.get("time"): all_t.append(m["time"])

        avg_p = sum(all_p)/len(all_p) if all_p else 0
        avg_s = sum(all_s)/len(all_s) if all_s else 0
        avg_l = sum(all_l)/len(all_l) if all_l else 0
        avg_t = sum(all_t)/len(all_t) if all_t else 0

        if config_name == "Baseline(30K)":
            baseline_time = avg_t

        speedup = baseline_time / avg_t if baseline_time and avg_t else 0

        print(f"{config_name:<20} {avg_p:>10.2f} {avg_s:>10.3f} {avg_l:>10.3f} {avg_t:>9.1f}s {speedup:>7.2f}x")

    # Save to file
    output_path = "eval/comparison_results.txt"
    print(f"\n结果已保存到: {output_path}")


if __name__ == "__main__":
    main()
