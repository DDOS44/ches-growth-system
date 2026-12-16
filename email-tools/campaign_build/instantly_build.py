#!/usr/bin/env python3
"""Create the three CHES campaigns in Instantly as DRAFTS. Never activates anything."""
import os
CSR1 = os.environ.get("CHES_CSR1", "<CSR-1 number>")   # CHES's CSR-1 registration number, from the private data pack
import os
import json, re, sys, urllib.request, urllib.error

BASE = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
tok = re.search(r"^CHES_INSTANTLY=(.+)$", open(BASE + ".env").read(), re.M).group(1).strip()
H = {"Authorization": "Bearer " + tok, "Content-Type": "application/json",
     "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/129 Safari/537.36"}


def call(method, path, body=None):
    req = urllib.request.Request("https://api.instantly.ai/api/v2" + path, method=method,
                                 data=json.dumps(body).encode() if body else None, headers=H)
    try:
        return json.loads(urllib.request.urlopen(req, timeout=90).read())
    except urllib.error.HTTPError as e:
        return {"ERR": e.code, "body": e.read().decode()[:500]}


INBOXES = [a["email"] for a in call("GET", "/accounts?limit=50").get("items", [])]

SIGN = "\n\nRegards,\n{{sendingAccountName}}"
CRED = ("In 39 years we've reached 2,00,000+ people, working with Delhi's Directorate of "
        "Health Services and the Delhi State AIDS Control Society.")
CRED_SHORT = ("In 39 years we've reached 2,00,000+ people, working with Delhi's Directorate "
              "of Health Services.")
CTA = "Would a one-page summary of what we'd run for {{companyName}} be useful? A yes or no is enough."

IDENT = {
 "CSR_OWNERS": "I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a registered CSR implementing agency. " + CRED,
 "COMPLIANCE": "I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a registered CSR implementing agency (CSR-1: " + CSR1 + ", with 80G). " + CRED_SHORT,
 "ROUTERS":    "I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a registered CSR implementing agency. " + CRED,
}
PS = "\n\nP.S. If CSR partnerships sit with a colleague, their name is enough and I'll reach out myself."


def step1_long(camp):
    return ("Hi {{firstName}},\n\n{{icebreaker}}\n\n" + IDENT[camp] + "\n\n{{offer}}\n\n" + CTA
            + SIGN + (PS if camp == "ROUTERS" else ""))


def step1_short(camp):
    ident = ("I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a registered "
             "CSR implementing agency (CSR-1: " + CSR1 + "). " + CRED_SHORT) if camp == "COMPLIANCE" else \
            ("I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society. " + CRED_SHORT)
    return ("Hi {{firstName}},\n\nIs {{companyName}} open to a new implementing partner for its "
            "{{state}} CSR this year?\n\n" + ident + "\n\nA yes or no is enough.")


def step2(camp):
    extra = "\n\nOr if it's a colleague's call, their name is enough." if camp == "ROUTERS" else ""
    reg = " (CSR-1: " + CSR1 + ")" if camp == "COMPLIANCE" else ""
    return ("Hi {{firstName}},\n\nQuick follow-up on my note below.\n\nIn short: we're a registered CSR "
            "implementing agency" + reg + ", and in 39 years we've reached 2,00,000+ people. {{offer_short}}"
            "\n\nWould the one-page summary be useful? A yes or no is enough." + extra + SIGN)


STEP3 = ("Hi {{firstName}},\n\nHalf of this financial year is still ahead.\n\nIf any of {{companyName}}'s "
         "{{state}} CSR is still unallocated, {{programme_singular}} can be planned and delivered well "
         "before year-end, fully documented for your filing.\n\nWould a one-page summary be useful? "
         "A yes or no is enough." + SIGN)
STEP4 = ("Hi {{firstName}},\n\nLast note on the {{programme_plural}} in {{state}}.\n\nIs this a no, or a "
         "not-now? Either answer helps, and I won't write again after this.\n\nHave a good week."
         "\n{{sendingAccountName}}")

SCHEDULE = {"schedules": [{"name": "IST business hours",
                           "timing": {"from": "10:00", "to": "17:00"},
                           "days": {"0": False, "1": True, "2": True, "3": True, "4": True, "5": True, "6": False},
                           "timezone": "Asia/Kolkata"}]}


def sequence(camp):
    v1 = [{"subject": "{{companyName}} CSR filing", "body": step1_long(camp)}]
    if camp != "ROUTERS":
        v1.append({"subject": "{{companyName}} CSR filing", "body": step1_short(camp)})
    return [{"steps": [
        {"type": "email", "delay": 0, "variants": v1},
        {"type": "email", "delay": 3, "variants": [{"subject": "", "body": step2(camp)}]},
        {"type": "email", "delay": 4, "variants": [{"subject": "{{firstName}}, {{state}} CSR this year?", "body": STEP3}]},
        {"type": "email", "delay": 5, "variants": [{"subject": "{{firstName}}, should I stop?", "body": STEP4}]},
    ]}]


NAMES = {"CSR_OWNERS": "CHES R1 - CSR Owners", "COMPLIANCE": "CHES R1 - Compliance",
         "ROUTERS": "CHES R1 - Routers"}

for camp in ["CSR_OWNERS", "COMPLIANCE", "ROUTERS"]:
    body = {
        "name": NAMES[camp],
        "campaign_schedule": SCHEDULE,
        "sequences": sequence(camp),
        "email_list": INBOXES,
        "daily_limit": 150,
        "stop_on_reply": True,
        "stop_for_company": True,
        "stop_on_auto_reply": False,
        "link_tracking": False,
        "open_tracking": False,
        "text_only": True,
        "insert_unsubscribe_header": True,
        "allow_risky_contacts": False,
        "email_gap": 9,
        "random_wait_max": 5,
    }
    res = call("POST", "/campaigns", body)
    if "ERR" in res:
        print(f"{camp}: FAILED {res['ERR']} {res['body']}")
    else:
        print(f"{camp}: created id={res.get('id')} status={res.get('status')} "
              f"steps={len(res.get('sequences',[{}])[0].get('steps',[]))} "
              f"variants_step1={len(res.get('sequences',[{}])[0].get('steps',[{}])[0].get('variants',[]))}")
