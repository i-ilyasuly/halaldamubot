#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""«Halal ma?» жаңарту конфигурациясын Firestore-ға (`app_config/mobile_release`) тексеріп салу құралы.

Мысалы:
  python3 tools/publish_release.py release.json --dry-run
  python3 tools/publish_release.py release.json --apply
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app_version


def main():
    p = argparse.ArgumentParser(description="Validate and publish Halal ma? release config to Firestore.")
    p.add_argument("json_file", help="Path to release config JSON file")
    p.add_argument("--apply", action="store_true", help="Write validated config to Firestore app_config/mobile_release")
    p.add_argument("--dry-run", action="store_true", help="Validate only without writing (default)")
    args = p.parse_args()

    with open(args.json_file, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    errors = app_version.validate_release_config(cfg)
    if errors:
        print("ҚАТЕ — конфигурация жарамсыз:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(1)

    print("ТЕКСЕРІС ӨТТІ ✅")
    for plat in ("android", "ios"):
        if plat in cfg:
            pc = cfg[plat]
            print(f"  {plat}: min_build={pc.get('min_build')} latest_build={pc.get('latest_build')} version={pc.get('latest_version')}")
    print(f"  releases: {len(cfg.get('releases') or [])}")

    if not args.apply or args.dry_run:
        print("Dry-run: Firestore-ға ештеңе жазылған жоқ. Жазу үшін --apply беріңіз.")
        return

    from google.cloud import firestore
    db = firestore.Client()
    db.collection(app_version.COLLECTION).document(app_version.DOCUMENT).set(cfg)
    print(f"ЖАЗЫЛДЫ ✅ {app_version.COLLECTION}/{app_version.DOCUMENT}")


if __name__ == "__main__":
    main()
