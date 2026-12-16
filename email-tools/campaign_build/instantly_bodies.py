#!/usr/bin/env python3
"""The agreed email bodies (Draft 4 + final CTA wording), one source of truth for Instantly.

Steps 1-2 only — Steps 3-4 stay out of the live sequence until Steps 1-2 earn them.
Merge fields: {{firstName}} {{companyName}} {{sendingAccountFirstName}} {{sendingAccountName}}
plus per-lead custom vars {{icebreaker}} {{offer}} {{offer_short}} {{state}}.
"""
import os
CSR1 = os.environ.get("CHES_CSR1", "<CSR-1 number>")   # CHES's CSR-1 registration number, from the private data pack
SIGN = "\n\nRegards,\n{{sendingAccountName}}"
CRED = ("In 39 years we've reached 2,00,000+ people, working with Delhi's Directorate of "
        "Health Services and the Delhi State AIDS Control Society.")
CRED_SHORT = "In 39 years we've reached 2,00,000+ people, working with Delhi's Directorate of Health Services."
CTA1 = "Would it help if I sent a short overview of what we'd run for {{companyName}}? A yes or no is enough."
CTA2 = "Would the overview be useful? A yes or no is enough."
IDENT = {
    "CSR Owners": "I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a registered CSR implementing agency. " + CRED,
    "Compliance": "I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a registered CSR implementing agency (CSR-1: " + CSR1 + ", with 80G). " + CRED_SHORT,
    "Routers":    "I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a registered CSR implementing agency. " + CRED,
}
PS = "\n\nP.S. If CSR partnerships sit with a colleague, their name is enough and I'll reach out myself."


def step1_long(camp):
    return ("Hi {{firstName}},\n\n{{icebreaker}}\n\n" + IDENT[camp] + "\n\n{{offer}}\n\n" + CTA1
            + SIGN + (PS if camp == "Routers" else ""))


def step1_short(camp):
    ident = ("I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society, a registered CSR "
             "implementing agency (CSR-1: " + CSR1 + "). " + CRED_SHORT) if camp == "Compliance" else \
            ("I'm {{sendingAccountFirstName}} from Chhavi Health & Educational Society. " + CRED_SHORT)
    return ("Hi {{firstName}},\n\nIs {{companyName}} open to a new implementing partner for its "
            "{{state}} CSR this year?\n\n" + ident + "\n\nA yes or no is enough.")


def step2(camp):
    extra = "\n\nOr if it's a colleague's call, their name is enough." if camp == "Routers" else ""
    reg = " (CSR-1: " + CSR1 + ")" if camp == "Compliance" else ""
    return ("Hi {{firstName}},\n\nQuick follow-up on my note below.\n\nIn short: we're a registered CSR "
            "implementing agency" + reg + ", and in 39 years we've reached 2,00,000+ people. {{offer_short}}"
            "\n\n" + CTA2 + extra + SIGN)


def sequence(camp, fmt):
    v1 = [{"subject": "{{companyName}} CSR filing", "body": fmt(step1_long(camp))}]
    if camp != "Routers":
        v1.append({"subject": "{{companyName}} CSR filing", "body": fmt(step1_short(camp))})
    return [{"steps": [
        {"type": "email", "delay": 0, "variants": v1},
        {"type": "email", "delay": 3, "variants": [{"subject": "", "body": fmt(step2(camp))}]},
    ]}]


def as_plain(t):
    return t


def as_html(t):
    """Instantly's editor stores bodies as <div> lines; text_only strips it back to plain text on send."""
    out = []
    for line in t.split("\n"):
        out.append("<div><br></div>" if not line.strip() else "<div>" + line.replace("&", "&amp;") + "</div>")
    return "".join(out)
