#!/usr/bin/env python3
"""Sync the kanji picture folder (N5 Kanji/) with the app's cloud database.

Run:  python3 dataset/sync_kanji_pics.py

What it does, in order:
1. RENAME  — camera-named photos (IMG_*.jpg etc.) whose exact byte size matches
   an uploaded file in the cloud record are renamed to that upload's kanji
   (the app stores uploads byte-identical to the original photo, so size is a
   reliable fingerprint). Photos with no upload match are listed for manual
   naming — name them <kanji>.jpg and run the script again.
2. ATTACH  — every kanji in kanji.md that has NO image in the cloud mapping but
   has a matching <kanji>.jpg in this folder gets the photo uploaded and
   attached (new f_kimg_ id, files metadata, kimg mapping) exactly the way the
   app itself does it. No device-side repair needed.
3. VERIFY + MAP — re-checks that every mapped kanji resolves to a bucket
   object, then writes kanji-image-map.json next to this script.

The cloud credential below is the same publishable (public, browser-safe) key
the app itself ships with — safe to keep in this repo.
"""
import json, os, re, sys, time, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
PICS = os.path.join(HERE, "N5 Kanji")
KANJI_MD = os.path.join(HERE, "kanji.md")
MAP_JSON = os.path.join(HERE, "kanji-image-map.json")

BASE = "https://xntlkyjjxhtmojaamxvc.supabase.co"
KEY = "sb_publishable_lShSA_dy3AYAGRx0Qy_p8Q_nKJTLyBw"
BUCKET = "jl-files"
USER = "main"
IMG_EXT = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
           "svg": "image/svg+xml", "webp": "image/webp", "gif": "image/gif"}

def hdrs(extra=None):
    h = {"apikey": KEY, "Authorization": "Bearer " + KEY}
    if extra: h.update(extra)
    return h

def api(path, body=None, method=None, extra=None):
    req = urllib.request.Request(BASE + path, data=(json.dumps(body).encode() if body is not None else None),
                                  headers=hdrs(extra), method=method or ("POST" if body is not None else "GET"))
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else None

def get_record():
    rows = api("/rest/v1/user_data?select=data&user_id=eq." + USER)
    return rows[0]["data"] if rows else {"prefs": {}, "files": {"added": []}}

def save_record(data):
    data["_sync"] = {"at": int(time.time() * 1000), "dev": "dataset sync_kanji_pics"}
    api("/rest/v1/user_data", {"user_id": USER, "data": data}, method="POST",
        extra={"Content-Type": "application/json", "Prefer": "resolution=merge-duplicates"})

def bucket_names():
    names, off = set(), 0
    while True:
        b = api("/storage/v1/object/list/" + BUCKET,
                {"prefix": USER + "/", "limit": 100, "offset": off, "sortBy": {"column": "name", "order": "asc"}},
                extra={"Content-Type": "application/json"}) or []
        if not b: break
        names.update(i["name"] for i in b); off += 100
        if len(b) < 100: break
    return names

def read_kanji_md():
    rows = []
    for line in open(KANJI_MD, encoding="utf-8"):
        m = re.match(r"\| (\S+) \| (\S+) \|", line)
        if m and m.group(1) != "id":
            rows.append((m.group(1), m.group(2)))
    return rows

def main():
    if not os.path.isdir(PICS):
        sys.exit("picture folder not found: " + PICS)
    rec = get_record()
    kimg = rec["prefs"].setdefault("kimg", {})
    meta_by_size = {}
    for m in rec["files"]["added"]:
        meta_by_size.setdefault(m.get("size"), []).append(m)

    photos = sorted(f for f in os.listdir(PICS) if f.rsplit(".", 1)[-1].lower() in IMG_EXT or re.match(r"[A-Za-z][A-Za-z0-9_]*\d", f))
    local = {f: os.path.getsize(os.path.join(PICS, f)) for f in photos}
    renamed, unmatched = 0, []
    for f in photos:
        if re.match(r"[A-Za-z][A-Za-z0-9_]*\d", f):  # camera-style name (IMG_123, DSC01234, PXL_...)
            ms = meta_by_size.get(local[f])
            if ms:
                m = ms[0]
                base = re.match(r"kanji_(.+)\.\w+$", m.get("name", "") or "")
                target = (base.group(1) if base else m["id"]) + ".jpg"
                dst = os.path.join(PICS, target)
                n = 2
                while os.path.exists(dst):
                    dst = os.path.join(PICS, "%s (%d).jpg" % (target, n)); n += 1
                os.rename(os.path.join(PICS, f), dst)
                renamed += 1
            else:
                unmatched.append(f)
    if renamed:
        print("renamed %d photo(s) to their kanji" % renamed)
    if unmatched:
        print("NOT identified (name them <kanji>.jpg by hand and run again):")
        for f in unmatched: print("  -", f, "(%d bytes)" % local[f])

    kanji_rows = read_kanji_md()
    photos = sorted(f for f in os.listdir(PICS) if f.rsplit(".", 1)[-1].lower() in IMG_EXT)
    attached = 0
    for kid, char in kanji_rows:
        cands = [f for f in photos if f.rsplit(".", 1)[0] == char]
        if not cands or kid in kimg:
            continue
        photo = cands[0]
        ext = photo.rsplit(".", 1)[-1].lower()
        path = os.path.join(PICS, photo)
        blob = open(path, "rb").read()
        fid = "f_kimg_%s_%d" % (kid, int(time.time() * 1000))
        req = urllib.request.Request(BASE + "/storage/v1/object/" + BUCKET + "/" + USER + "/" + fid,
            data=blob, headers=hdrs({"x-upsert": "true", "Content-Type": IMG_EXT[ext]}), method="POST")
        with urllib.request.urlopen(req, timeout=120) as r:
            assert r.status in (200, 201), (fid, r.status)
        rec["files"]["added"].append({"id": fid, "cat": "image", "name": "kanji_%s.%s" % (char, ext),
            "type": IMG_EXT[ext], "size": len(blob), "added": time.strftime("%Y-%m-%d")})
        kimg[kid] = fid
        attached += 1
        print("attached %s (%s) -> %s" % (char, kid, fid))
    if attached:
        save_record(rec)
        print("cloud record updated (%d new image(s))" % attached)

    # verify + map
    rec = get_record(); kimg = rec["prefs"].get("kimg", {})
    names = bucket_names()
    meta = {m["id"]: m for m in rec["files"]["added"]}
    photos = sorted(f for f in os.listdir(PICS) if f.rsplit(".", 1)[-1].lower() in IMG_EXT)
    sizes = {f: os.path.getsize(os.path.join(PICS, f)) for f in photos}
    missing = [fid for fid in kimg.values() if fid not in names]
    mapping = {}
    for kid, fid in kimg.items():
        m = meta.get(fid, {})
        mapping[kid] = {"kanji": next((c for k, c in kanji_rows if k == kid), "?"), "fileId": fid,
                        "name": m.get("name"), "size": m.get("size"), "added": m.get("added"),
                        "photo": next((f for f, s in sizes.items() if s == m.get("size")), None)}
    json.dump({"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "count": len(mapping),
               "note": "Regenerated by sync_kanji_pics.py. Photos: dataset/N5 Kanji (named by kanji); "
                        "blobs: Supabase jl-files bucket under fileId; mapping: kimg pref in user_data.",
               "mapping": mapping}, open(MAP_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    no_photo = [v["kanji"] for v in mapping.values() if not v["photo"]]
    print("mapping: %d kanji | bucket: %d objects | missing from bucket: %s | without local photo: %s"
          % (len(mapping), len(names), missing or "none", no_photo or "none"))
    if missing:
        sys.exit("WARNING: some mapped images are not in the bucket — re-run or investigate.")

if __name__ == "__main__":
    main()
