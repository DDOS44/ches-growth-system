"""Round 6 (S7): ONE read-only look at csr.gov.in (MCA's CSR data portal): which public pages exist and which hold data behind a captcha.
A captcha is a human gate: it is never solved. The report says what is captcha-gated and hands it back with the steps.
Result: data/csr_gov_in_once.json. Run once; re-run only on the operator's word."""
import datetime as dt
import os
import re

from . import config as C
from . import fetch_pages as FP
from . import state as S

BASE = "https://csr.gov.in/content/csr/global/master/home/ExploreCsrData/"
PAGES = {"state_wise": BASE + "mis-reports/state-wise-report.html", "company_wise": BASE + "company-wise.html",
         "sector_wise": BASE + "mis-reports/development-sector-wise.html", "dynamic_report": BASE + "dynamic-csr-report-search.html"}
OUT = os.path.join(C.DATA, "csr_gov_in_once.json")


def classify(text):
    """captcha-gated when the page asks for a captcha before a report; table header only otherwise."""
    gated = bool(re.search(r"(?i)enter captcha|captcha:\s", text or ""))
    return "captcha_gated" if gated else ("readable" if len(text or "") > 1500 else "empty")


def run(fetch_one=FP.fetch_one, path=None, today=None):
    today = today or dt.date.today()
    rows = {}
    for k, u in PAGES.items():
        r = fetch_one(dict(pid="csrgov_" + k, url=u, cert=False, chrome=False), 0)
        rows[k] = dict(url=u, status=r.get("status"), how=r.get("how"), chars=len(r.get("text") or ""), error=r.get("error", ""), state=classify(r.get("text")) if r.get("text") else "not_read")
    out = dict(read_on=today.isoformat(), pages=rows,
               hand_back=[k for k, v in rows.items() if v["state"] == "captcha_gated"],
               how_to=("Open the page in your own browser, pick the financial year / state / company, solve the captcha yourself and use 'Download Report'. "
                       "The radar never solves captchas and never reads these tables."))
    S.write_json(path or OUT, out)
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=1))
