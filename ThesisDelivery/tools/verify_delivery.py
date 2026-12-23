"""Independent read-only source and secret checks for delivered ZIPs."""

import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ThesisDelivery"
ARCHIVES = OUT / "Archives"
PATTERNS = [re.compile(x, re.I) for x in [rb"sk-[A-Za-z0-9_-]{20,}", rb"ghp_[A-Za-z0-9]{30,}", rb"AKIA[0-9A-Z]{16}", rb"Bearer\s+[A-Za-z0-9._~-]{25,}"]]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    result = {}
    for name in ("DSim_Thesis_ALL_CSV_AND_TABLES.zip", "DSim_Thesis_Essential_Evidence.zip"):
        path = ARCHIVES / name
        prefix = path.stem
        with zipfile.ZipFile(path) as z:
            manifest = json.loads(z.read(f"{prefix}/archive_manifest.json"))
            assert z.testzip() is None
            names = z.namelist()
            assert len(names) == len(set(names))
            source_mismatches = []
            secret_hits = []
            archives = {}
            for entry, meta in manifest["files"].items():
                data = z.read(entry)
                assert sha(data) == meta["sha256"], entry
                source = meta["source"]
                if source not in {"generated", "generated index"}:
                    if "!/" in source:
                        outer, inner = source.split("!/", 1)
                        if outer not in archives:
                            archives[outer] = zipfile.ZipFile(ROOT / outer)
                        original = archives[outer].read(inner)
                    else:
                        original = (ROOT / source).read_bytes()
                    if sha(original) != meta["sha256"]:
                        source_mismatches.append(source)
                if any(p.search(data) for p in PATTERNS):
                    secret_hits.append(entry)
            for a in archives.values():
                a.close()
        whole = hashlib.sha256(path.read_bytes()).hexdigest()
        sidecar = (ARCHIVES / (name + ".sha256")).read_text(encoding="ascii").split()[0]
        assert whole == sidecar
        result[name] = {"entries": len(names), "sources_checked": len(manifest["files"]), "source_mismatches": source_mismatches,
                        "possible_secret_hits": secret_hits, "crc_pass": True, "zip_sha256": whole}
    (OUT / "final_integrity_verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: {"entries": v["entries"], "sources_checked": v["sources_checked"],
                           "source_mismatches": len(v["source_mismatches"]), "possible_secret_hits": len(v["possible_secret_hits"])} for k, v in result.items()}))
    if any(v["source_mismatches"] or v["possible_secret_hits"] for v in result.values()):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
