#!/usr/bin/env python3
"""
lgs_drive — a county's records as the vendor delivered them, read from the OneDrive
folder the link points at: the folder tree, and any file by its path, into
cad_local/raw/<county>/ (gitignored).
    python3 platform/etl/lgs_drive.py --county Martin --link <1drv.ms link> --tree                 # the folder tree with sizes, cached
    python3 platform/etl/lgs_drive.py --county Martin --link <link> --get "OPR Index"             # every file under a folder
    python3 platform/etl/lgs_drive.py --county Martin --link <link> --get "Official Public Records/OPR Vol 60.pdf"
    python3 platform/etl/lgs_drive.py --county Martin --link <link> --volumes OPR --vol 60        # one volume by book and number
The link must be an "anyone with the link" share: the client redeems it the way the
OneDrive web app does for a visitor (a short-lived anonymous token), reads the listing,
and downloads by the item's own download address. Nothing is written to the drive.
The link is read from --link or the ACRE_LGS_LINK environment variable and is never
stored in the repository. Downloads are skipped when the file is already in place at
the listed size, so a run can be repeated.
"""
from __future__ import annotations
import argparse, base64, json, os, re, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
API = "https://my.microsoftpersonalcontent.com/_api/v2.0"
TOKEN_URL = "https://api-badgerp.svc.ms/v1.0/token"
APP_ID = "5cbed6ac-a083-4e14-b191-b4ba07653de2"                   # the OneDrive web app's own anonymous-visitor id
BOOKS = {"OPR": "Official Public Records", "DR": "Deed Records", "DT": "Deed Trust", "OGL": "OGL Records", "DCM": "District Court Minutes",
         "PM": "Probate Minutes", "FN": "Field Notes", "ACL": "ACL", "AJ": "Abstract of Judgement", "MML": "Mechanics Lein", "FTL": "Federal Tax Lein",
         "STL": "State Tax Lein", "PLAT": "Plats Vol 1-5", "IDX": "Index Books"}


class Drive:
    def __init__(self, link: str, county: str, cad_dir: str | None = None):
        self.link = link; self.county = county
        self.raw = os.path.join(cad_dir or os.path.join(ROOT, "cad_local"), "raw", county.lower())
        os.makedirs(self.raw, exist_ok=True)
        self.enc = "u!" + base64.urlsafe_b64encode(link.encode()).decode().rstrip("=")
        self._token = None; self._token_at = 0.0; self._root = None

    def token(self) -> str:
        if self._token and time.time() - self._token_at < 20 * 60:
            return self._token
        r = urllib.request.Request(TOKEN_URL, data=json.dumps({"appId": APP_ID}).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=60) as h:
            self._token = json.loads(h.read())["token"]; self._token_at = time.time()
        return self._token

    def _get(self, url: str) -> dict:
        for attempt in range(4):
            try:
                r = urllib.request.Request(url, headers={"Authorization": "Badger " + self.token(), "Prefer": "autoredeem", "Accept": "application/json"})
                with urllib.request.urlopen(r, timeout=90) as h:
                    return json.loads(h.read())
            except Exception as e:
                if attempt == 3: raise
                time.sleep(2 * (attempt + 1)); self._token = None
        raise RuntimeError("unreachable")

    def root(self) -> dict:
        if self._root is None:
            self._root = self._get(f"{API}/shares/{self.enc}/driveItem?$expand=children")
        return self._root

    def children(self, item_id: str) -> list[dict]:
        drive = self.root()["parentReference"]["driveId"]
        url = f"{API}/drives/{drive}/items/{item_id}/children?$top=200"; out = []
        while url:
            d = self._get(url); out += d.get("value", []); url = d.get("@odata.nextLink")
        return out

    def item(self, path: str) -> dict:
        """The item at a slash path under the shared folder."""
        node = self.root(); kids = node.get("children") or self.children(node["id"])
        for part in [p for p in path.split("/") if p]:
            nxt = next((k for k in kids if k["name"].lower() == part.lower()), None)
            if nxt is None:
                raise FileNotFoundError(f"{path}: no '{part}' under {node.get('name')}")
            node = nxt; kids = self.children(node["id"]) if "folder" in node else []
        return node

    def tree(self, use_cache: bool = True) -> dict:
        """The whole folder tree with sizes, cached in cad_local/raw/<county>/tree.json."""
        cache = os.path.join(self.raw, "tree.json")
        if use_cache and os.path.exists(cache):
            return json.load(open(cache))
        def walk(node, depth):
            out = {"name": node["name"], "id": node["id"], "size": node.get("size"), "folder": "folder" in node}
            if "folder" in node and depth < 4:
                out["children"] = [walk(k, depth + 1) for k in self.children(node["id"])]
            return out
        t = walk(self.root(), 0); t["read"] = time.strftime("%Y-%m-%d %H:%M")
        json.dump(t, open(cache, "w"), indent=0)
        return t

    def download(self, node: dict, rel: str) -> str:
        """One file to raw/<rel>, skipped when already there at the listed size."""
        fn = os.path.join(self.raw, rel); os.makedirs(os.path.dirname(fn), exist_ok=True)
        if os.path.exists(fn) and os.path.getsize(fn) == node.get("size"):
            return fn
        url = node.get("@content.downloadUrl") or self._get(f"{API}/drives/{self.root()['parentReference']['driveId']}/items/{node['id']}").get("@content.downloadUrl")
        for attempt in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url), timeout=1800) as h, open(fn + ".part", "wb") as fh:
                    while True:
                        b = h.read(1 << 20)
                        if not b: break
                        fh.write(b)
                os.replace(fn + ".part", fn)
                return fn
            except Exception:
                if attempt == 3: raise
                time.sleep(3 * (attempt + 1))
        raise RuntimeError("unreachable")

    def get(self, path: str) -> list[str]:
        """A file, or every file under a folder (one level), by path."""
        node = self.item(path)
        if "folder" not in node:
            return [self.download(node, path)]
        out = []
        for k in self.children(node["id"]):
            if "folder" in k:
                for kk in self.children(k["id"]):
                    if "folder" not in kk: out.append(self.download(kk, f"{path}/{k['name']}/{kk['name']}"))
            else:
                out.append(self.download(k, f"{path}/{k['name']}"))
        return out

    def volume(self, book: str, vol: int) -> str:
        """The scanned volume PDF for a book code and number: raw/volumes/<book>/<vol>.pdf."""
        folder = BOOKS[book.upper()]
        kids = self.children(self.item(folder)["id"])
        pat = re.compile(rf"^{re.escape(book)}\s*vol\.?\s*0*{vol}\b.*\.pdf$", re.I)
        hit = next((k for k in kids if pat.match(k["name"])), None)
        if hit is None:
            raise FileNotFoundError(f"{book} volume {vol}: no such file under {folder}")
        return self.download(hit, f"volumes/{book.upper()}/{vol}.pdf")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--link", default=os.environ.get("ACRE_LGS_LINK"))
    ap.add_argument("--tree", action="store_true"); ap.add_argument("--get"); ap.add_argument("--volumes"); ap.add_argument("--vol", type=int)
    ap.add_argument("--cad-dir")
    a = ap.parse_args()
    if not a.link:
        sys.exit("--link or ACRE_LGS_LINK")
    d = Drive(a.link, a.county, a.cad_dir)
    if a.tree:
        t = d.tree(use_cache=False)
        def show(n, ind=0):
            print("  " * ind + f"{n['name']}  {(n.get('size') or 0) / 1e9:.2f} GB" + (f"  ({len(n.get('children', []))} items)" if n.get("folder") else ""))
            for c in n.get("children", [])[:0]: show(c, ind + 1)
        print(f"{t['name']}: {len(t.get('children', []))} folders, {sum((c.get('size') or 0) for c in t.get('children', [])) / 1e9:.1f} GB")
        for c in t.get("children", []): show(c, 1)
    if a.get:
        for fn in d.get(a.get): print(fn, os.path.getsize(fn))
    if a.volumes and a.vol:
        fn = d.volume(a.volumes, a.vol); print(fn, os.path.getsize(fn))


if __name__ == "__main__":
    main()
