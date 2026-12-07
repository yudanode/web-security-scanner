from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

from .ai import ai_narrative
from .engine import run_audit
from .report import build_report

DEFAULT_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hasil")


def _slug(host: str) -> str:
    return "".join(c if c.isalnum() or c in "-." else "-" for c in host).strip("-")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="webaudit",
        description="Audit keamanan web pasif dan pembuatan laporan Word profesional.",
    )
    parser.add_argument("url", help="URL target, mis. https://sso.pnm.ac.id/")
    parser.add_argument("--out-dir", default=DEFAULT_OUT, help="Direktori keluaran (default: tools/webaudit/hasil)")
    parser.add_argument("--timeout", type=float, default=15.0, help="Timeout per request (detik)")
    parser.add_argument("--no-path-probe", action="store_true", help="Lewati probing berkas sensitif")
    parser.add_argument("--ai", action="store_true", help="Gunakan 'cmd -p' untuk ringkasan dan rekomendasi")
    parser.add_argument("--ai-timeout", type=int, default=180, help="Timeout panggilan AI (detik)")
    parser.add_argument("--title", default=None, help="Judul laporan")
    parser.add_argument("--client", default="-", help="Nama klien/organisasi")
    parser.add_argument("--author", default="Tim Keamanan Informasi", help="Penyusun laporan")
    parser.add_argument("--classification", default="CONFIDENTIAL", help="Klasifikasi dokumen")
    parser.add_argument("--no-json", action="store_true", help="Jangan menulis ringkasan JSON")
    args = parser.parse_args(argv)

    print(f"[*] Memindai {args.url} ...", file=sys.stderr)
    data = run_audit(args.url, timeout=args.timeout, include_path_probe=not args.no_path_probe)

    if args.ai:
        print("[*] Menyusun narasi dengan 'cmd -p' ...", file=sys.stderr)
        ai = ai_narrative(data, timeout=args.ai_timeout)
        data["ai"] = ai
        if ai.get("error"):
            print(f"[!] AI gagal: {ai['error']}", file=sys.stderr)
        else:
            print("[+] Narasi AI berhasil dibuat.", file=sys.stderr)

    os.makedirs(args.out_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    host = (data["target"].split("//", 1)[-1].split("/", 1)[0])
    base = os.path.join(args.out_dir, f"audit-{_slug(host)}-{stamp}")

    meta = {
        "title": args.title or f"Laporan Audit Keamanan {host}",
        "client": args.client,
        "author": args.author,
        "classification": args.classification,
    }
    docx_path = build_report(data, base + ".docx", meta)
    json_path = None
    if not args.no_json:
        json_path = base + ".json"
        with open(json_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)

    summary = data["summary"]
    counts = summary["counts"]
    print("\n=== Ringkasan Audit ===")
    print(f"Target     : {data['target']}")
    print(f"HTTP       : {data['status']}")
    print(f"Peringkat  : {summary['rating']} (skor {summary['score']}/100, grade {summary['grade']})")
    print(f"Temuan     : {summary['total']} "
          f"(Kritis {counts['Critical']}, Tinggi {counts['High']}, Sedang {counts['Medium']}, "
          f"Rendah {counts['Low']}, Info {counts['Info']})")
    print(f"Laporan    : {docx_path}")
    if json_path:
        print(f"Data JSON  : {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
