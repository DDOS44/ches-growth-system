#!/usr/bin/env python3
"""Download the attachment of a DevNetJobsIndia notice (ASP.NET postback), then repair the file.

Usage: python3 -I devnet_download.py <job_id> <output_stem>
Why: the notice page shows only part of the real tender (a DevNet listing had 8 sections; the attached
document had 15 sections and Annexures A to D: budget ceiling, QCBS weights, payment schedule, penalties).
The server appends page HTML after the .docx bytes, so the file is cut at the zip end-of-central-directory
record. Also writes <output_stem>-text.txt (paragraphs and tables in order). Standard library only."""
import html, http.cookiejar, re, struct, sys, urllib.parse, urllib.request, zipfile

def main(job, stem):
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [("User-Agent", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36")]
    url = f"https://www.devnetjobsindia.org/JobDescription.aspx?Job_Id={job}"
    page = op.open(url, timeout=40).read().decode("utf8", "ignore")
    form = {}
    for m in re.finditer(r'<input[^>]*type="hidden"[^>]*>', page):
        s = m.group(0); n = re.search(r'name="([^"]+)"', s); v = re.search(r'value="([^"]*)"', s)
        if n: form[n.group(1)] = html.unescape(v.group(1)) if v else ""
    form["__EVENTTARGET"] = "ctl00$ContentPlaceHolder1$JD1$lbAttach1"; form["__EVENTARGUMENT"] = ""
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(), headers={"Referer": url})
    b = op.open(req, timeout=60).read()
    if b[:2] == b"PK":
        e = b.rfind(b"PK\x05\x06"); cl = struct.unpack("<H", b[e + 20:e + 22])[0]; b = b[:e + 22 + cl]
        open(stem + ".docx", "wb").write(b)
        x = zipfile.ZipFile(stem + ".docx").read("word/document.xml").decode("utf8", "ignore")
        body = re.search(r"<w:body>(.*)</w:body>", x, re.S).group(1)
        def pt(p): return re.sub(r"<[^>]+>", "", re.sub(r"<w:br/>", "\n", re.sub(r"<w:tab/>", "\t", p))).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'")
        out = []
        for m in re.finditer(r"<w:tbl>.*?</w:tbl>|<w:p[ >].*?</w:p>", body, re.S):
            s = m.group(0)
            if s.startswith("<w:tbl>"):
                for r in re.findall(r"<w:tr[ >].*?</w:tr>", s, re.S):
                    out.append("| " + " | ".join(" ".join(pt(p).strip() for p in re.findall(r"<w:p[ >].*?</w:p>", c, re.S)).strip() for c in re.findall(r"<w:tc>.*?</w:tc>", r, re.S)) + " |")
            elif pt(s).strip(): out.append(pt(s).strip())
        open(stem + "-text.txt", "w").write("\n".join(out)); print("saved", stem + ".docx and -text.txt,", len(out), "lines")
    elif b[:4] == b"%PDF":
        open(stem + ".pdf", "wb").write(b); print("saved", stem + ".pdf")
    else:
        print("unexpected response; first bytes", b[:60])

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
