#!/usr/bin/env python3
"""
lgs_pageimg — one page of a delivered file as an image, for the viewer, without the whole file: a
PDF page is taken out of the volume on the drive by byte range (its page object, the scan it draws,
nothing else) and written as a one-page PDF that pdftoppm renders; a TIFF page comes from the file
(the per-page TIFFs are small). A copy of the source already in the cache is used instead.
    python3 platform/etl/lgs_pageimg.py --county Martin --page "S206b2ce8a987#p10" --out /tmp/p10.png
Rendered pages are cached under cad_local/page_cache/<source_id>/<n>.png (regenerable, not in git).
"""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lgs_manifest import RemoteFile, _MiniPDF  # noqa: E402

CACHE = os.path.join(ROOT, "cad_local", "page_cache")
REF = re.compile(rb"(\d+)\s+(\d+)\s+R\b")
INHERIT = (b"Resources", b"MediaBox", b"CropBox", b"Rotate")


class PagePDF(_MiniPDF):
    def body(self, num: int) -> bytes:
        """An object's own bytes: its dictionary (and stream), without 'n g obj' and 'endobj'."""
        e = self.xref.get(num)
        if e is None:
            raise KeyError(num)
        if e[0] == "2":
            return self.obj(num).strip()
        buf = self._chunk(e[1], 1 << 16)
        m = re.match(rb"\s*\d+\s+\d+\s+obj\s*", buf)
        start = m.end() if m else 0
        d = self._own_dict(buf[start:])
        after = buf[start + len(d):start + len(d) + 32]
        if d and re.match(rb"\s*stream", after):
            lm = re.search(rb"/Length\s+(\d+)(\s+\d+\s+R)?", d)
            n = int(lm.group(1)) if lm and not lm.group(2) else None
            if lm and lm.group(2):
                n = int(re.search(rb"\d+", self.body(int(lm.group(1)))).group(0))
            st = start + len(d) + after.find(b"stream") + 6
            buf = self._chunk(e[1], st + 2 + (n or 0) + 32)
            if buf[st:st + 2] == b"\r\n": st += 2
            elif buf[st:st + 1] in (b"\n", b"\r"): st += 1
            return d + b"\nstream\n" + buf[st:st + n] + b"\nendstream"
        end = buf.find(b"endobj", start)
        return buf[start:end].strip()

    def page(self, n: int) -> tuple[int, dict]:
        """The page object for page n (from 1) and the attributes it inherits from the page tree."""
        node = self._dict(self.obj(self.trailer["Root"]))["Pages"]
        inherited: dict = {}; skip = 0
        while True:
            raw = self._own_dict(self.body(node))
            for k in INHERIT:
                m = re.search(rb"/" + k + rb"\s*(\d+\s+\d+\s+R|\[[^\]]*\]|<<.*?>>|\d+)", raw, re.S)
                if m and k not in inherited: inherited[k] = m.group(1)
            if re.search(rb"/Type\s*/Page\b", raw):
                return node, inherited
            kids = [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", re.search(rb"/Kids\s*\[([^\]]*)\]", raw).group(1))]
            for k in kids:
                kr = self._own_dict(self.body(k))
                cnt = int(re.search(rb"/Count\s+(\d+)", kr).group(1)) if re.search(rb"/Type\s*/Pages", kr) else 1
                if skip + cnt >= n:
                    node = k; inherited = {kk: v for kk, v in inherited.items()}
                    for kk in INHERIT:                              # the nearer node's value wins
                        m = re.search(rb"/" + kk + rb"\s*(\d+\s+\d+\s+R|\[[^\]]*\]|<<.*?>>|\d+)", kr, re.S)
                        if m: inherited[kk] = m.group(1)
                    break
                skip += cnt
            else:
                raise IndexError(f"page {n} past the page tree")

    def one_page_pdf(self, n: int) -> bytes:
        pnum, inh = self.page(n)
        objs: dict[int, bytes] = {}; order: list[int] = []
        def take(num: int):
            if num in objs: return
            b = self.body(num); objs[num] = b; order.append(num)
            head = self._own_dict(b) if b.startswith(b"<<") else b
            if num == pnum:
                head = re.sub(rb"/Parent\s+\d+\s+\d+\s+R", b"", head)
                head = re.sub(rb"/Annots\s*(\[[^\]]*\]|\d+\s+\d+\s+R)", b"", head)
            for m in REF.finditer(head):
                take(int(m.group(1)))
        take(pnum)
        for v in inh.values():
            for m in REF.finditer(v):
                take(int(m.group(1)))
        renum = {old: i + 3 for i, old in enumerate(order)}
        def fix(b: bytes) -> bytes:
            return REF.sub(lambda m: f"{renum.get(int(m.group(1)), 0)} 0 R".encode(), b)
        out = bytearray(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n"); offs = {}
        offs[1] = len(out); out += b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        offs[2] = len(out); out += f"2 0 obj\n<< /Type /Pages /Kids [{renum[pnum]} 0 R] /Count 1 >>\nendobj\n".encode()
        for old in order:
            b = objs[old]
            if old == pnum:
                d = self._own_dict(b); rest = b[len(d):]
                d = re.sub(rb"/Parent\s+\d+\s+\d+\s+R", b"", d); d = re.sub(rb"/Annots\s*(\[[^\]]*\]|\d+\s+\d+\s+R)", b"", d)
                extra = b"".join(b"/" + k + b" " + v + b" " for k, v in inh.items() if not re.search(rb"/" + k + rb"\b", d))
                b = d[:-2] + b" /Parent 2 0 R " + extra + b">>" + rest
            if b.startswith(b"<<") and b"stream" in b:
                d = self._own_dict(b); b = fix(d) + b[len(d):]               # the stream's bytes are copied as they are
            else:
                b = fix(b)
            offs[renum[old]] = len(out); out += f"{renum[old]} 0 obj\n".encode() + b + b"\nendobj\n"
        n_obj = len(order) + 3
        x = len(out); out += f"xref\n0 {n_obj}\n0000000000 65535 f \n".encode()
        for i in range(1, n_obj):
            out += f"{offs[i]:010d} 00000 n \n".encode()
        out += f"trailer\n<< /Size {n_obj} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()
        return bytes(out)


def manifest_row(county: str, source_id: str) -> dict:
    p = os.path.join(ROOT, "data", "records", county.lower(), "manifest", "files.jsonl")
    for line in open(p):
        if f'"source_id": "{source_id}"' in line:
            return json.loads(line)
    raise KeyError(source_id)


def page_png(county: str, page_id: str, dpi: int = 110, link: str | None = None) -> str:
    """The page rendered to PNG (cached). page_id is <source_id>#p<n>."""
    sid, n = page_id.split("#p"); n = int(n)
    dest = os.path.join(CACHE, sid, f"{n}_{dpi}.png")
    if os.path.exists(dest):
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    rec = manifest_row(county, sid)
    if not rec.get("format"):                                             # not counted yet: the name says what it is
        rec["format"] = "pdf" if rec["path"].lower().endswith(".pdf") else "tiff"
    local = os.path.join(ROOT, "cad_local", "raw", county.lower(), rec["path"])
    with tempfile.TemporaryDirectory(dir=os.path.dirname(dest)) as tmp:
        if rec.get("format") == "pdf":
            if os.path.exists(local) and os.path.getsize(local) == rec["bytes"]:
                src, page = local, n
            else:
                from lgs_drive import Drive, API
                d = Drive(link or os.environ.get("ACRE_LGS_LINK"), county)
                drive_id = d.root()["parentReference"]["driveId"]
                f = RemoteFile(lambda: d._get(f"{API}/drives/{drive_id}/items/{rec['drive_id']}")["@content.downloadUrl"], rec["bytes"])
                src = os.path.join(tmp, "page.pdf"); open(src, "wb").write(PagePDF(f).one_page_pdf(n)); page = 1
            subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(dpi), "-gray", "-png", "-singlefile", src, os.path.join(tmp, "out")],
                           check=True, capture_output=True, timeout=300)
            os.replace(os.path.join(tmp, "out.png"), dest)
        else:
            if not (os.path.exists(local) and os.path.getsize(local) == rec["bytes"]):
                from lgs_drive import Drive
                d = Drive(link or os.environ.get("ACRE_LGS_LINK"), county)
                local = d.download({"id": rec["drive_id"], "size": rec["bytes"]}, rec["path"])
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = None
            im = Image.open(local); im.seek(n - 1)
            dpi_in = (im.info.get("dpi") or (300, 300))[0] or 300
            s = dpi / float(dpi_in)
            im.convert("L").resize((max(1, round(im.width * s)), max(1, round(im.height * s)))).save(dest)
    return dest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--page", required=True); ap.add_argument("--dpi", type=int, default=110)
    ap.add_argument("--out"); ap.add_argument("--link", default=os.environ.get("ACRE_LGS_LINK"))
    a = ap.parse_args()
    p = page_png(a.county, a.page, a.dpi, a.link)
    if a.out:
        import shutil; shutil.copy(p, a.out)
    print(p)


if __name__ == "__main__":
    main()
