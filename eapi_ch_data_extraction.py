#################################################################
#!/usr/bin/env python3
"""
Download images from Europeana using the Europeana REST API.

Usage:
    python download_europeana_images.py --query "monet" --max 20 --outdir ./images --apikey YOUR_KEY
"""
import os
import argparse
import json
from urllib.parse import urlencode
import requests
from tqdm import tqdm
from concurrent.futures import ThreadPoolExecutor

SEARCH_URL = "https://api.europeana.eu/record/v2/search.json"
RECORD_URL = "https://api.europeana.eu/record/v2/{id}.json"

def search_europeana(query, apikey, rows=100, start=1):
    params = {"query": query, "wskey": apikey, "rows": rows, "start": start}
    r = requests.get(SEARCH_URL, params=params, timeout=20)
    r.raise_for_status()
    return r.json()

def get_record(record_id, apikey):
    url = RECORD_URL.format(id=record_id)
    r = requests.get(url, params={"wskey": apikey}, timeout=20)
    r.raise_for_status()
    return r.json()

def extract_image_urls(item):
    # Typical fields with image links: 'edmIsShownBy' (original), 'edmPreview' (thumbnail)
    urls = []
    if "edmIsShownBy" in item and item["edmIsShownBy"]:
        if isinstance(item["edmIsShownBy"], list):
            urls.extend(item["edmIsShownBy"])
        else:
            urls.append(item["edmIsShownBy"])
    if "edmPreview" in item and item["edmPreview"]:
        if isinstance(item["edmPreview"], list):
            urls.extend(item["edmPreview"])
        else:
            urls.append(item["edmPreview"])
    return [u for u in urls if isinstance(u, str)]

def allowed_by_rights(item, allow_public_only=True):
    # Field names vary; 'edmRights' or 'rights' may exist
    rights = item.get("edmRights") or item.get("rights")
    if not rights:
        return not allow_public_only  # if we require public and no info, skip
    if isinstance(rights, list):
        rights = " ".join(rights)
    # Very basic check: allow if it contains 'creativecommons' or 'public domain'
    rights_lower = rights.lower()
    if "creativecommons" in rights_lower or "public domain" in rights_lower or "cc0" in rights_lower:
        return True
    return not allow_public_only  # rely on user choice

def download_file(url, dest_path, timeout=30):
    try:
        with requests.get(url, stream=True, timeout=timeout) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0))
            with open(dest_path, "wb") as f, tqdm(
                total=total, unit="B", unit_scale=True, desc=os.path.basename(dest_path), leave=False
            ) as bar:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        bar.update(len(chunk))
        return True
    except Exception as e:
        print(f"Failed to download {url}: {e}")
        return False

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--query", required=True, help="Search query for Europeana")
    p.add_argument("--apikey", required=False, help="Europeana API key (or set EUROPEANA_APIKEY env)")
    p.add_argument("--outdir", default="downloads", help="Directory to save images")
    p.add_argument("--max", type=int, default=10, help="Max number of items to download")
    p.add_argument("--rows", type=int, default=100, help="Results per search page (max 100)")
    p.add_argument("--allow-nonpublic", action="store_true", help="Also download images without clear open rights")
    args = p.parse_args()

    apikey = args.apikey or os.getenv("EUROPEANA_APIKEY")
    if not apikey:
        p.error("API key is required via --apikey or EUROPEANA_APIKEY env var")

    os.makedirs(args.outdir, exist_ok=True)

    downloaded = 0
    start = 1
    while downloaded < args.max:
        resp = search_europeana(args.query, apikey, rows=args.rows, start=start)
        items = resp.get("items", [])
        if not items:
            break

        tasks = []
        with ThreadPoolExecutor(max_workers=6) as ex:
            for item in items:
                if downloaded >= args.max:
                    break
                if not allowed_by_rights(item, allow_public_only=not args.allow_nonpublic):
                    continue
                urls = extract_image_urls(item)
                if not urls:
                    # Try to fetch the full record to find more fields
                    rec_id = item.get("id")
                    if rec_id:
                        try:
                            rec = get_record(rec_id, apikey)
                            rec_item = rec.get("object", {})
                            urls = extract_image_urls(rec_item)
                        except Exception:
                            urls = []
                if not urls:
                    continue
                # prioritize edmIsShownBy (full) over preview
                url = urls[0]
                ext = os.path.splitext(url.split("?")[0])[1] or ".jpg"
                safe_id = item.get("id", f"item_{start}")
                dest = os.path.join(args.outdir, f"{safe_id.replace('/', '_')}{ext}")
                # schedule download
                tasks.append((url, dest, item))

            # run downloads
            for url, dest, item in tasks:
                if downloaded >= args.max:
                    break
                ok = download_file(url, dest)
                if ok:
                    # save metadata next to file
                    meta_path = dest + ".json"
                    with open(meta_path, "w", encoding="utf-8") as mf:
                        json.dump({
                            "id": item.get("id"),
                            "title": item.get("title"),
                            "rights": item.get("edmRights") or item.get("rights"),
                            "source_url": url
                        }, mf, ensure_ascii=False, indent=2)
                    downloaded += 1

        start += args.rows
        if start > resp.get("totalResults", start):
            break

    print(f"Done — downloaded {downloaded} images to {args.outdir}")

if __name__ == "__main__":
    main()