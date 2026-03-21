#!/usr/bin/env python3
"""gen_table.py — 收集结果，生成 eval/comparison_results_{gpu_type}.md

用法:
    python eval/gen_table.py --gpu-type v100
    python eval/gen_table.py --gpu-type a100
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATASETS = {
    "MipNeRF360": ["bicycle","garden","stump","room","counter","kitchen","bonsai"],
    "Tanks&Temples": ["truck","train"],
    "DeepBlending": ["playroom","drjohnson"],
}
CFGS = [
    ("Baseline(30K)", "baseline", ""),
    ("Standard(28K)", "28k", "_28k"),
    ("Flash(16K)",    "16k", "_16k"),
]

def read_scene(tag, scene, suffix):
    log = ROOT / "eval" / "logs" / f"{tag}_{scene}.log"
    t = gs = None
    if log.exists():
        for line in log.read_text().splitlines():
            m = re.search(r"Training time:\s*([\d.]+)", line)
            if m: t = float(m.group(1))
            m = re.search(r"Gaussian number:\s*(\d+)", line)
            if m: gs = int(m.group(1))
    rj = ROOT / "output" / f"{scene}{suffix}" / "results.json"
    p = s = l = None
    if rj.exists():
        d = json.loads(rj.read_text())
        v = list(d.values())[0]
        if isinstance(v, dict) and "PSNR" in v:
            p, s, l = v["PSNR"], v["SSIM"], v["LPIPS"]
    return p, s, l, t, gs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpu-type", default="v100", help="GPU type for filename, e.g. v100, a100, 4090")
    args = parser.parse_args()
    gpu_type = args.gpu_type.lower().replace(" ", "_")

    data = {}
    for _, tag, suf in CFGS:
        for sc in sum(DATASETS.values(), []):
            data[(tag, sc)] = read_scene(tag, sc, suf)

    out = ROOT / "eval" / f"comparison_results_{gpu_type}.md"
    lines = []
    def pr(s=""): lines.append(s)

    pr(f"# AutoFasterGS Evaluation Results ({gpu_type.upper()})")
    pr()
    pr(f"> Hardware: {gpu_type.upper()}  ")
    pr("> Seed: 42, cudnn.deterministic=True  ")
    pr("> Baseline: original FastGS code (30K iterations, num_cams=10)  ")
    pr("> Standard(28K): num_cams=4, progressive resolution, lambda_dssim=0.25  ")
    pr("> Flash(16K): Standard + SparseGaussianAdam + interval=200 + grad_thresh=0.0001  ")
    pr()

    for ds_name, scenes in DATASETS.items():
        pr(f"## {ds_name}")
        pr()
        h1 = "| Scene |"
        h2 = "|-------|"
        for label, *_ in CFGS:
            h1 += f" PSNR↑ | SSIM↑ | LPIPS↓ | Time↓ | #GS |"
            h2 += "------:|------:|-------:|------:|----:|"
        pr(h1)
        pr(h2)

        sums = {tag: {"p":[],"s":[],"l":[],"t":[]} for _,tag,_ in CFGS}
        for sc in scenes:
            row = f"| {sc} |"
            for label, tag, suf in CFGS:
                p, s, l, t, gs = data[(tag, sc)]
                if p and t:
                    gs_k = f"{gs//1000}K" if gs else "-"
                    row += f" {p:.2f} | {s:.3f} | {l:.3f} | {t:.0f}s | {gs_k} |"
                    sums[tag]["p"].append(p); sums[tag]["s"].append(s)
                    sums[tag]["l"].append(l); sums[tag]["t"].append(t)
                else:
                    row += " - | - | - | - | - |"
            pr(row)

        bl_avg_t = None
        row = "| **Average** |"
        for label, tag, suf in CFGS:
            S = sums[tag]; n = len(S["p"])
            if n:
                ap=sum(S["p"])/n; as_=sum(S["s"])/n; al=sum(S["l"])/n; at=sum(S["t"])/n
                if tag == "baseline": bl_avg_t = at
                spd = bl_avg_t/at if bl_avg_t else 0
                row += f" **{ap:.2f}** | **{as_:.3f}** | **{al:.3f}** | **{at:.0f}s ({spd:.2f}x)** | |"
            else:
                row += " - | - | - | - | |"
        pr(row)
        pr()

    pr("## Overall (11 scenes)")
    pr()
    pr("| Config | PSNR↑ | SSIM↑ | LPIPS↓ | Avg Time↓ | Speedup |")
    pr("|--------|------:|------:|-------:|----------:|--------:|")
    bl_t = None
    for label, tag, suf in CFGS:
        pp=[]; ss=[]; ll=[]; tt=[]
        for sc in sum(DATASETS.values(), []):
            p,s,l,t,gs = data[(tag,sc)]
            if p: pp.append(p); ss.append(s); ll.append(l)
            if t: tt.append(t)
        ap=sum(pp)/len(pp); as_=sum(ss)/len(ss); al=sum(ll)/len(ll); at=sum(tt)/len(tt)
        if tag=="baseline": bl_t=at
        spd=bl_t/at if bl_t and at else 0
        pr(f"| **{label}** | {ap:.2f} | {as_:.3f} | {al:.3f} | {at:.1f}s | **{spd:.2f}x** |")

    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
