#!/usr/bin/env python3
"""Validate directory.json exactly as strictly as the doctors app (v26) parses it.

Usage:
  validate_directory.py FILE_OR_URL [--previous FILE_OR_URL]

Exit 0 = safe to publish, 1 = would break the app (or is not an upgrade).
Mirrors lib/main.dart: Directory._parse/_stamp/load, Entry, Clinic, Phone,
and the governorates use in Home. Dart's `.cast<T>()` is lazy, so the app
only crashes when the list is drawn; we check element types up front anyway.
"""
import json, re, sys, urllib.request

def load(src):
    if src.startswith(("http://", "https://")):
        req = urllib.request.Request(src, headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=20) as r:
            if r.status != 200:
                raise RuntimeError(f"HTTP {r.status}")
            return r.read().decode("utf-8")
    with open(src, encoding="utf-8") as f:
        return f.read()

def stamp(j):
    v = j.get("version")
    v = int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0
    u = re.sub(r"-", "", str(j.get("updated") or ""))
    return v * 100000000 + (int(u) if re.fullmatch(r"[0-9]+", u) else 0)

def is_int(x): return isinstance(x, int) and not isinstance(x, bool)
def is_str_list(x): return isinstance(x, list) and all(isinstance(s, str) for s in x)

def validate(j):
    errs = []
    if not isinstance(j, dict): return ["top level must be an object"]
    if not isinstance(j.get("entries"), list): errs.append("entries must be a list")
    v = j.get("version")
    if not (isinstance(v, (int, float)) and not isinstance(v, bool)) or v < 1:
        errs.append("version must be a number >= 1")
    u = j.get("updated")
    if not (isinstance(u, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", u)):
        errs.append("updated must be a string YYYY-MM-DD")
    g = j.get("governorates")
    gov_cities = set()
    if not isinstance(g, list) or not g:
        errs.append("governorates must be a non-empty list")
    else:
        for i, x in enumerate(g):
            if not isinstance(x, dict): errs.append(f"governorates[{i}] must be an object"); continue
            if not isinstance(x.get("name"), str): errs.append(f"governorates[{i}].name must be a string")
            if not is_str_list(x.get("cities")): errs.append(f"governorates[{i}].cities must be a list of strings")
            else: gov_cities.update(x["cities"])
    seen = {}
    for i, e in enumerate(j.get("entries") if isinstance(j.get("entries"), list) else []):
        w = f"entries[{i}]"
        if not isinstance(e, dict): errs.append(f"{w} must be an object"); continue
        if is_int(e.get("id")):
            if e["id"] in seen: errs.append(f"{w}.id {e['id']} duplicates entries[{seen[e['id']]}]")
            seen[e["id"]] = i
            w = f"entries[{i}] (id {e['id']})"
        else: errs.append(f"{w}.id must be an integer")
        for k in ("city", "name", "kind", "tier"):
            if not isinstance(e.get(k), str): errs.append(f"{w}.{k} must be a string")
        if "related" in e and e["related"] is not None and not isinstance(e["related"], str):
            errs.append(f"{w}.related must be a string if present")
        if not is_str_list(e.get("specialties")): errs.append(f"{w}.specialties must be a list of strings")
        if isinstance(e.get("city"), str) and gov_cities and e["city"] not in gov_cities:
            errs.append(f"{w}.city '{e['city']}' is not listed in governorates")
        cl = e.get("clinics")
        if not isinstance(cl, list): errs.append(f"{w}.clinics must be a list"); continue
        for ci, c in enumerate(cl):
            cw = f"{w}.clinics[{ci}]"
            if not isinstance(c, dict): errs.append(f"{cw} must be an object"); continue
            if "address" in c and c["address"] is not None and not isinstance(c["address"], str):
                errs.append(f"{cw}.address must be a string if present")
            if "hours" in c and c["hours"] is not None and not isinstance(c["hours"], str):
                errs.append(f"{cw}.hours must be a string if present")
            ph = c.get("phones")
            if not isinstance(ph, list): errs.append(f"{cw}.phones must be a list"); continue
            for pi, p in enumerate(ph):
                pw = f"{cw}.phones[{pi}]"
                if not isinstance(p, dict): errs.append(f"{pw} must be an object"); continue
                if not isinstance(p.get("number"), str): errs.append(f"{pw}.number must be a string")
                if not is_str_list(p.get("flags")): errs.append(f"{pw}.flags must be a list of strings (use [] if none)")
    return errs

def main(argv):
    if not argv or argv[0].startswith("-"):
        print(__doc__); return 2
    src, prev = argv[0], None
    if "--previous" in argv: prev = argv[argv.index("--previous") + 1]
    try: raw = load(src)
    except Exception as ex: print(f"FAIL: cannot read {src}: {ex}"); return 1
    try: j = json.loads(raw)
    except Exception as ex: print(f"FAIL: not valid JSON: {ex}"); return 1
    errs = validate(j)
    if prev and not errs:
        try:
            pj = json.loads(load(prev))
            if stamp(j) <= stamp(pj):
                errs.append(f"stamp {stamp(j)} (version {j.get('version')}, updated {j.get('updated')}) is not greater than the published "
                            f"{stamp(pj)} (version {pj.get('version')}, updated {pj.get('updated')}): the app would ignore it. Raise 'version'.")
        except Exception as ex:
            print(f"note: could not read previous copy ({ex}); skipped stamp comparison")
    if errs:
        print(f"FAIL: {len(errs)} problem(s) in {src}")
        for e in errs[:50]: print("  -", e)
        if len(errs) > 50: print(f"  ... and {len(errs)-50} more")
        return 1
    print(f"OK: {src}: version {j['version']}, updated {j['updated']}, {len(j['entries'])} entries, stamp {stamp(j)}")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
