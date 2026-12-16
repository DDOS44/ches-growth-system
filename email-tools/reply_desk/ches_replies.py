#!/usr/bin/env python3
"""CHES reply desk — runs every 2 minutes from a scheduler (launchd, cron or systemd).

1. New reply in Instantly (CHES campaigns only) -> classify + draft with Claude -> WhatsApp to the alert chat (CHES_ALERT_JID).
2. The operator answers in that chat:
       ok R3              send the draft as is
       edit R3 <text>     send <text> instead (the body only; signature is added)
       skip R3            send nothing
3. On send: reply goes out in the same thread from the same inbox, the reply is logged,
   and for POSITIVE replies the lead is marked Interested and their colleagues are
   block-listed (Instantly has no per-lead pause; unblock = delete the block-list entry).
Out-of-office and bounces are logged only; no WhatsApp noise.

State: data/replies-state.json   Log: data/replies-log.csv   Run log: ~/.ches-replies.log
"""
import csv, datetime as dt, json, os, re, sys, time, urllib.request, urllib.error, fcntl

BASE = (os.environ.get("CHES_HOME") or os.getcwd()).rstrip("/") + "/"
STATE = BASE + "data/replies-state.json"
LOG = BASE + "data/replies-log.csv"
MASTER = BASE + "data/CHES-ALL-LEADS.csv"
GROUP = os.environ.get("CHES_ALERT_JID", "")        # the WhatsApp chat that receives reply drafts (set in the environment)
BRIDGE = os.environ.get("CHES_WA_BRIDGE", "http://127.0.0.1:3001")
BROCHURE = "https://chhavisociety.org/CHES-Brochure.pdf"
MODEL = "anthropic/claude-sonnet-5.5"
CAMPAIGNS = {"<CSR_OWNERS_CAMPAIGN_ID>": "CSR Owners",
             "<COMPLIANCE_CAMPAIGN_ID>": "Compliance",
             "<ROUTERS_CAMPAIGN_ID>": "Routers"}
try:  # the 6 one-email "resurface" campaigns (30 Sep delay bug) are CHES campaigns too
    CAMPAIGNS.update({cid: "Resurface" for cid in json.load(open(BASE + "data/resurface-campaign-ids.json")).values()})
except Exception:
    pass
try:  # CHES Referrals (warm emails to people a lead pointed us to)
    CAMPAIGNS[json.load(open(BASE + "data/referral-campaign-id.json"))["id"]] = "Referrals"
except Exception:
    pass
try:  # R2 campaigns (21 Oct 2026): company secretaries + executives, same personalised copy + router line
    CAMPAIGNS.update({cid: nm for nm, cid in json.load(open(BASE + "data/r2-campaign-ids.json")).items()})
except Exception:
    pass
SINCE = "2026-09-30T00:00:00.000Z"


def env(name):
    for f in (BASE + ".env", os.path.expanduser("~/.zprofile")):
        m = re.search(rf"^(?:export\s+)?{name}=[\"']?([^\"'\n]+)", open(f).read(), re.M)
        if m:
            return m.group(1).strip()
    return os.environ.get(name, "")


IH = {"Authorization": "Bearer " + env("CHES_INSTANTLY"), "Content-Type": "application/json",
      "User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/537.36 Chrome/129 Safari/537.36"}


def http(method, url, body=None, headers=None, timeout=60):
    req = urllib.request.Request(url, method=method, headers=headers or {"Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        raw = urllib.request.urlopen(req, timeout=timeout).read()
        return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        return {"ERR": e.code, "body": e.read().decode()[:300]}


def inst(method, path, body=None):
    return http(method, "https://api.instantly.ai/api/v2" + path, body, IH, 90)


def wa(text):
    return http("POST", BRIDGE + "/send", {"jid": GROUP, "text": text})


def log(msg):
    print(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def plain(html):
    t = re.sub(r"<(style|head|script)[^>]*>.*?</\1>", "", html or "", flags=re.I | re.S)   # Outlook CSS leaked into text
    t = re.sub(r"<br\s*/?>|</div>|</p>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"&nbsp;", " ", t).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    t = "\n".join(l.strip() for l in t.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def strip_quoted(t):
    """Keep only what the lead wrote, not our email quoted below it."""
    for pat in (r"\n\s*On .{5,120}wrote:", r"\n\s*From:\s", r"\n-{2,}\s*Original Message", r"\n\s*>",
                r"(?i)\n\s*(regards|warm regards|best regards|kind regards|thanks|thanks & regards|thank you|"
                r"best|sincerely|cheers)\s*[,.!]?\s*(\n|$)",
                r"(?i)the information contained in this", r"(?i)\n\s*disclaimer", r"(?i)\n\s*sent from my"):
        m = re.search(pat, t)
        if m:
            t = t[:m.start()]
    return re.sub(r"\n{2,}", "\n\n", t.replace("\xa0", " ")).strip()


def as_html(t):
    return "".join("<div><br></div>" if not l.strip() else "<div>" + l.replace("&", "&amp;") + "</div>"
                   for l in t.split("\n"))


PLAYBOOK = """You handle replies to CHES cold emails. CHES = Chhavi Health & Educational Society, a Delhi NGO
(registered 1987, CSR-1 <CSR1>, 80G; 12A is provisional) that runs fully managed CSR programmes:
health camps, school programmes, village camps, women's programmes, first aid & fire safety training.
Our cold email asked: "Would it help if I sent a short overview of what we'd run for {company}? A yes or no is enough."

Classify the lead's reply as exactly one of:
POSITIVE   - yes / interested / send it / tell me more
REFERRAL   - points us to someone else (capture that person's name + email if given)
QUESTION   - asks something specific (cost, registrations, locations, past work) without a clear yes
NOT_NOW    - not interested, no budget, maybe later, already committed
OOO        - out of office / auto-reply
UNSUBSCRIBE- asks to stop / remove / angry
OTHER      - anything else

Draft the reply BODY only (no greeting line problems: start "Hi {first}," ; no signature, it is added later).
Rules: short, plain, warm, no hype, no em dashes, Indian business English. Never invent facts, prices, dates,
people or numbers. If a question needs a fact not given here, say we'll confirm it on a short call or by email.
- POSITIVE: thank them in one line; give the overview link {brochure}; one line "For {company}, the closest fit is
  our {programme} in {state}. Page 3 has the details."; then ask for a 15-minute call with Dr. Sanjeev Arora and Raghav Anand:
  "Tell us a day that suits you this week and we'll send an invite."
- REFERRAL: thank them; say we'll reach out to that person directly; then one line: "Our overview is here in case it is useful: {brochure}". Nothing else.
- QUESTION: answer only from facts above, share the overview link {brochure}, offer a 15-minute call.
- NOT_NOW: one or two lines, gracious, leave the door open for next financial year's CSR plan, then one line: "Our overview is here in case it is useful later: {brochure}". No pitch.
- OOO / UNSUBSCRIBE / OTHER: draft "" (empty) unless OTHER clearly needs a human reply.

Return ONLY JSON: {"category": "...", "summary": "<= 12 words", "referral_name": "", "referral_email": "",
"timeline": "<when they said to come back, e.g. 'April 2027', else ''>", "draft": "..."}"""
PLAYBOOK = PLAYBOOK.replace("<CSR1>", os.environ.get("CHES_CSR1", "(number in private pack)"))


def draft(lead, reply_text):
    first = (lead.get("first_name") or "there").strip()
    prompt = PLAYBOOK.replace("{brochure}", BROCHURE).replace("{company}", lead.get("company") or "your company") \
        .replace("{programme}", lead.get("programme_plural") or "programmes").replace("{state}", lead.get("state") or "your state") \
        .replace("{first}", first)
    body = {"model": MODEL, "temperature": 0.2, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": prompt},
                         {"role": "user", "content": f"Lead: {first} {lead.get('last_name','')}, {lead.get('title','')} at "
                                                     f"{lead.get('company','')}.\n\nTheir reply:\n{reply_text}"}]}
    r = http("POST", "https://openrouter.ai/api/v1/chat/completions", body,
             {"Authorization": "Bearer " + env("OPENROUTER_API_KEY"), "Content-Type": "application/json"}, 120)
    try:
        txt = r["choices"][0]["message"]["content"]
        return json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
    except Exception:
        return {"category": "OTHER", "summary": "could not classify", "draft": "", "error": str(r)[:200]}


def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return {"seen": [], "pending": {}, "handled_cmds": [], "n": 0, "accounts": {}}


def save_state(s):
    json.dump(s, open(STATE + ".tmp", "w"), indent=1)
    os.replace(STATE + ".tmp", STATE)


def write_log(row):
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["logged_at", "rid", "event", "category", "lead_email", "name", "company",
                                           "campaign", "inbox", "their_reply", "sent_reply", "note"], extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow({"logged_at": f"{dt.datetime.now():%Y-%m-%d %H:%M}", **row})


def signature(s, eaccount):
    if eaccount not in s["accounts"]:
        for a in inst("GET", "/accounts?limit=50").get("items", []):
            s["accounts"][a["email"]] = f"{a.get('first_name','')} {a.get('last_name','')}".strip()
    return s["accounts"].get(eaccount, "")


def leads_by_email():
    try:
        return {r["email"].lower(): r for r in csv.DictReader(open(MASTER, encoding="utf-8"))}
    except Exception:
        return {}


# ---------------- 1. new replies -> WhatsApp ----------------
def poll_replies(s, leads):
    items, after = [], None
    for _ in range(5):
        q = f"/emails?email_type=received&mode=emode_all&limit=50&min_timestamp_created={SINCE}"
        if after:
            q += f"&starting_after={after}"
        r = inst("GET", q)
        if "ERR" in r:
            log(f"instantly list error {r}"); return
        items += r.get("items", [])
        after = r.get("next_starting_after")
        if not after or not r.get("items"):
            break
    retry_alerts(s)
    fails = s.setdefault("fails", {})
    for e in sorted(items, key=lambda x: x.get("timestamp_created", "")):
        if e["id"] in s["seen"]:
            continue
        # 19 Nov 2026 fix: an email is marked seen only AFTER it is fully handled. Before, it was marked seen first,
        # so a draft timeout crashed the run and the reply was never logged or alerted (N S Mint, 19 Nov).
        try:
            handle_reply(s, leads, e)
        except Exception as ex:
            n = fails[e["id"]] = fails.get(e["id"], 0) + 1
            log(f"reply {e['id']} failed (attempt {n}): {ex!r}")
            if n < 3:
                continue          # not seen -> retried on the next run (every 2 min)
            frm = e.get("from_address_email") or "?"
            r = safe_wa(f"⚠️ *CHES reply from {frm}* could not be processed after 3 tries ({str(ex)[:80]}).\n"
                        f"Subject: {e.get('subject') or ''}\nRead it in Instantly Unibox and reply by hand.")
            write_log({"lead_email": frm, "rid": "", "event": "failed", "category": "ERROR",
                       "note": f"{str(ex)[:120]} | whatsapp {'ok' if r.get('ok') else 'FAILED'}"})
        s["seen"].append(e["id"])
        fails.pop(e["id"], None)
        save_state(s)             # persist after every email so a later crash can't undo this one


def safe_wa(text):
    """wa() that never raises: a down bridge returns an error dict instead of crashing the run."""
    try:
        return wa(text)
    except Exception as ex:
        return {"ERR": "bridge", "body": str(ex)[:200]}


def retry_alerts(s):
    """Re-send WhatsApp alerts that failed earlier (bridge was down), so a drafted reply is never silent."""
    for rid, p in list(s["pending"].items()):
        if p.get("alert_pending") and p.get("alert"):
            r = safe_wa(p["alert"])
            if r.get("ok"):
                p["alert_pending"] = False
                log(f"{rid} alert re-sent")


def draft_with_retry(lead, text, tries=2):
    last = None
    for i in range(tries):
        try:
            return draft(lead, text)
        except Exception as ex:      # timeout / network error from OpenRouter
            last = ex
            time.sleep(5)
    return {"category": "OTHER", "summary": "could not draft", "draft": "", "error": repr(last)[:200]}


def handle_reply(s, leads, e):
    frm = (e.get("from_address_email") or "").lower()
    if re.search(r"mailer-daemon|postmaster", frm):
        write_log({"lead_email": frm, "rid": "", "event": "ignored", "category": "BOUNCE/UNKNOWN", "note": "not a lead"}); return
    lead = leads.get(frm) or leads.get((e.get("lead") or "").lower()) or {}
    if not lead and "@" in frm:   # replied from an alias domain (e.g. we emailed a subsidiary domain and the reply came from the parent domain)
        lead = next((r for em, r in leads.items() if em.split("@")[0] == frm.split("@")[0]), {})
    text = strip_quoted(plain((e.get("body") or {}).get("html") or (e.get("body") or {}).get("text") or e.get("content_preview") or ""))
    # every campaign in the CHES workspace is watched; unknown ids (e.g. Paramount direct, new campaigns) are not skipped
    camp = CAMPAIGNS.get(e.get("campaign_id"), "Other CHES campaign" if e.get("campaign_id") else "No campaign (thread reply)")
    base = dict(lead_email=frm, name=f"{lead.get('first_name','')} {lead.get('last_name','')}".strip(),
                company=lead.get("company", ""), campaign=camp, inbox=e.get("eaccount", ""),
                their_reply=text[:1500])
    if not lead:   # a reply on our campaign is never dropped silently; surface it with what we have
        lead = {"email": frm, "first_name": (e.get("from_address_json") or [{}])[0].get("name", "") if isinstance(e.get("from_address_json"), list) else "",
                "company": frm.split("@")[-1]}
    if e.get("is_auto_reply"):
        write_log({**base, "rid": "", "event": "logged", "category": "OOO"}); return
    d = draft_with_retry(lead, text)
    cat = d.get("category", "OTHER")
    if cat == "OOO":
        write_log({**base, "rid": "", "event": "logged", "category": cat}); return
    s["n"] += 1
    rid = f"R{s['n']}"
    s["pending"][rid] = {"email_id": e["id"], "eaccount": e.get("eaccount"), "subject": e.get("subject") or "",
                         "category": cat, "draft": d.get("draft", ""), "lead": frm,
                         "company_legal": lead.get("company_legal", ""), "base": base,
                         "referral": [d.get("referral_name", ""), d.get("referral_email", "")],
                         "timeline": d.get("timeline", ""), "title": lead.get("title", ""),
                         "sent_at": time.time()}
    try:
        sig = signature(s, e.get("eaccount"))
    except Exception:
        sig = e.get("eaccount") or ""
    icon = {"POSITIVE": "🟢", "REFERRAL": "🔁", "QUESTION": "❓", "NOT_NOW": "⚪", "UNSUBSCRIBE": "⛔"}.get(cat, "✉️")
    msg = (f"{icon} *CHES reply {rid} — {cat}*\n"
           f"*{base['name']}*, {lead.get('title','')[:60]}\n*{base['company']}* · {base['campaign']} · via {e.get('eaccount')}\n\n"
           f"*They wrote:*\n{text[:900] or '(empty)'}\n\n")
    if d.get("error"):
        msg += "⚠️ _Could not draft (AI call failed twice). Read it in Instantly if the text above is cut._\n"
    if cat == "UNSUBSCRIBE":
        msg += f"No reply drafted. I'll leave them alone.\n`skip {rid}` to close, or `edit {rid} <text>` to reply anyway."
    elif d.get("draft"):
        msg += (f"*Draft reply* (signed {sig}):\n{d['draft']}\n\n"
                f"`ok {rid}` send · `edit {rid} <your text>` send yours · `skip {rid}` don't reply")
    else:
        msg += f"No draft. `edit {rid} <text>` to reply, or `skip {rid}`."
    if cat == "POSITIVE":
        msg += "\n_On send: marked Interested + their colleagues paused (block-listed)._"
    r = safe_wa(msg)
    if not r.get("ok"):   # bridge down: keep the alert and re-send it every run until it goes through
        s["pending"][rid]["alert"], s["pending"][rid]["alert_pending"] = msg, True
    write_log({**base, "rid": rid, "event": "drafted", "category": cat, "note": "whatsapp " + ("ok" if r.get("ok") else str(r)[:80])})
    log(f"{rid} {cat} {frm} -> whatsapp {r.get('ok')}")


# ---------------- 2. the operator's commands -> send ----------------
NOT_NOW_SHEET = os.environ.get("CHES_NOT_NOW_SHEET", "")   # "CHES — Not Now leads (re-contact later)"


def one_line(t):
    """Their reply as one readable line: drop the greeting/sign-off lines, collapse whitespace."""
    lines = [l.strip() for l in (t or "").splitlines() if l.strip()]
    lines = [l for l in lines if not re.match(r"^(hi|hello|dear|thanks|thank you|regards|best|warm regards)\b[^.]{0,30}[,!]?$", l, re.I)]
    return " ".join(lines)


def thread_history(lead_email):
    """Every email in the thread with this lead (ours + theirs), oldest first, as plain text."""
    r = inst("GET", f"/emails?mode=emode_all&limit=50&lead={urllib.request.quote(lead_email)}")
    out = []
    for e in sorted(r.get("items", []), key=lambda x: x.get("timestamp_created", "")):
        who = "US" if e.get("ue_type") in (1, 3) else "THEM"
        body = strip_quoted(plain((e.get("body") or {}).get("html") or (e.get("body") or {}).get("text") or ""))
        out.append(f"[{e.get('timestamp_created','')[:10]} {who} {e.get('from_address_email','')}] {e.get('subject','')}\n{body}")
    return "\n\n----------\n\n".join(out)


THREADS_GID = int(os.environ.get("CHES_THREADS_GID", "0"))   # "Email threads" tab in the Not Now sheet: one row per email, full text, wrapped


def thread_emails(lead_email):
    r = inst("GET", f"/emails?mode=emode_all&limit=50&lead={urllib.request.quote(lead_email)}")
    out = []
    for e in sorted(r.get("items", []), key=lambda x: x.get("timestamp_created", "")):
        out.append({"date": (e.get("timestamp_created") or "")[:10],
                    "who": "Us" if e.get("ue_type") in (1, 3) else "THEM",
                    "from": e.get("from_address_email", ""), "subject": e.get("subject", ""),
                    "body": strip_quoted(plain((e.get("body") or {}).get("html") or (e.get("body") or {}).get("text") or ""))})
    return out


def write_thread_tab(company, name, lead_email, sent_reply="", inbox=""):
    """Append the full conversation to the Email threads tab; return a link to where it starts."""
    import subprocess
    em = thread_emails(lead_email)
    if sent_reply and not any(sent_reply.strip()[:40] in x["body"] for x in em):
        em.append({"date": f"{dt.date.today()}", "who": "Us", "from": inbox, "subject": "(our reply)", "body": sent_reply})
    rows = [[company, name, x["date"], x["who"], x["from"], x["subject"], x["body"]] for x in em]
    r = subprocess.run([(os.environ.get("GWS_BIN") or "gws"), "sheets", "spreadsheets", "values", "append", "--params",
                        json.dumps({"spreadsheetId": NOT_NOW_SHEET, "range": "'Email threads'!A1", "valueInputOption": "RAW"}),
                        "--json", json.dumps({"values": rows})], capture_output=True, text=True, timeout=60)
    m = re.search(r"\"updatedRange\":\s*\"'Email threads'!A(\d+):G(\d+)", r.stdout)   # not tableRange
    if not m:
        return ""
    return f"https://docs.google.com/spreadsheets/d/{NOT_NOW_SHEET}/edit#gid={THREADS_GID}&range=A{m.group(1)}:G{m.group(2)}"


def add_not_now(p, sent_reply="", leads=None):
    """Append a not-now lead to the Google Sheet with everything needed to re-contact them next year.
    Re-contact = a month before their timeline, else next February."""
    import subprocess
    tl = p.get("timeline") or ""
    recontact = (f"1 month before {tl}" if tl else f"February {dt.date.today().year + 1}")
    b = p["base"]
    leads = leads or {}
    lead = leads.get(p["lead"]) or next((r for em, r in leads.items() if em.split("@")[0] == p["lead"].split("@")[0]), {})
    inst_email = lead.get("email") or p["lead"]
    facts = (f"FY{lead.get('fact_fy','')}: {lead.get('amt_text','')} into {lead.get('fact_sector','')} in {lead.get('fact_state','')}; "
             f"3-yr CSR in our areas ₹{lead.get('ches_3yr_cr','')} Cr") if lead.get("amt_text") else ""
    history = thread_history(inst_email)
    if sent_reply and sent_reply.strip()[:40] not in history:
        history += f"\n\n----------\n\n[{dt.date.today()} US {b['inbox']}] (our reply)\n{sent_reply}"
    row = [f"{dt.date.today()}", b["name"], p.get("title", ""), b["company"], b["lead_email"], b["campaign"],
           b["inbox"], one_line(b["their_reply"])[:1500], tl, recontact, "waiting",
           lead.get("company_legal", ""), lead.get("linkedin_url", ""), facts, inst_email, p.get("subject", ""),
           sent_reply, history[:45000],
           f'=HYPERLINK("{write_thread_tab(b["company"], b["name"], inst_email, sent_reply, b["inbox"])}","Read full conversation ->")']
    r = subprocess.run([(os.environ.get("GWS_BIN") or "gws"), "sheets", "spreadsheets", "values", "append", "--params",
                        json.dumps({"spreadsheetId": NOT_NOW_SHEET, "range": "'Not Now'!A1", "valueInputOption": "USER_ENTERED"}),
                        "--json", json.dumps({"values": [row]})], capture_output=True, text=True, timeout=60)
    return "updatedRange" in r.stdout


def colleagues(company_legal, lead_email, leads):
    return [e for e, r in leads.items() if r.get("company_legal") == company_legal and e != lead_email]


VOID_SHEET = os.environ.get("CHES_VOID_SHEET", "")   # "CHES — VOID companies (never email again)"
VOID_JSON = BASE + "data/void-companies.json"                 # same list, read by any new-lead build


def save_void(company, domains, people, replier):
    """Record a voided company in the Google Sheet + local JSON. Every new lead load must exclude these."""
    import subprocess
    try:
        v = json.load(open(VOID_JSON))
    except Exception:
        v = {"sheet": VOID_SHEET, "companies": []}
    v["companies"].append({"company_legal": company, "domains": list(domains), "voided": f"{dt.date.today()}"})
    json.dump(v, open(VOID_JSON, "w"), indent=1)
    row = [f"{dt.date.today()}", company, ", ".join(domains), ", ".join(people), "", replier, "voided from WhatsApp"]
    subprocess.run([(os.environ.get("GWS_BIN") or "gws"), "sheets", "spreadsheets", "values", "append", "--params",
                    json.dumps({"spreadsheetId": VOID_SHEET, "range": "Void!A1", "valueInputOption": "RAW"}),
                    "--json", json.dumps({"values": [row]})], capture_output=True, text=True, timeout=60)


def void_company(target, s, leads):
    """Company is a dead end (own CSR team / foundation, never uses NGOs): stop emailing EVERYONE there.
    target = R#, an email, or a domain. Blocks every known contact at that company, plus the company's
    email domain when no other company in our list shares it (catches people we haven't loaded yet)."""
    t = target.strip().lower()
    email = ""
    if re.fullmatch(r"r\d+", t):
        rid = t.upper()
        email = (s["pending"].get(rid) or {}).get("lead", "")
        if not email:
            for r in csv.DictReader(open(LOG, encoding="utf-8")):
                if r["rid"] == rid and r["lead_email"]:
                    email = r["lead_email"]
    elif "@" in t:
        email = t
    if email:
        lead = leads.get(email) or next((r for em, r in leads.items() if em.split("@")[0] == email.split("@")[0]), {})
        company = lead.get("company_legal", "")
        domains = {email.split("@")[1]} | ({em.split("@")[1] for em, r in leads.items() if r.get("company_legal") == company} if company else set())
    else:
        domains, company = {t}, ""
    if not domains or not all(domains):
        return f"void {target}: couldn't work out the company."
    owners = {}
    for em, r in leads.items():
        owners.setdefault(em.split("@")[1], set()).add(r.get("company_legal", ""))
    targets = sorted({em for em, r in leads.items() if (company and r.get("company_legal") == company) or em.split("@")[1] in domains and (not company or owners.get(em.split("@")[1]) == {company})})
    safe_domains = sorted(d for d in domains if len(owners.get(d, {company})) <= 1)
    shared = sorted(set(domains) - set(safe_domains))
    vals = targets + safe_domains + ([email] if email and email not in targets else [])
    res = inst("POST", "/block-lists-entries/bulk-create", {"bl_values": vals})
    if "ERR" in res:
        return f"⚠ void {target} failed: {str(res)[:150]}"
    if email:
        inst("POST", "/leads/update-interest-status", {"lead_email": email, "interest_value": -1})
    save_void(company, safe_domains or sorted(domains), targets, email)
    write_log({"rid": target.upper() if t.startswith("r") else "", "event": "void", "category": "VOID", "lead_email": email,
               "company": company or ",".join(domains), "note": f"blocked {len(targets)} contacts + domains {safe_domains}"})
    return (f"⛔ VOID: {company.rstrip('.') or ', '.join(domains)}. No more emails to anyone there.\n"
            f"Blocked {len(targets)} contacts" + (f" + whole domain {', '.join(safe_domains)}" if safe_domains else "") +
            (f"\n(Domain {', '.join(shared)} is shared with other companies in our list, so only these people are blocked, not the domain.)" if shared else ""))


def handle_commands(s, leads):
    r = http("GET", f"{BRIDGE}/messages/{urllib.request.quote(GROUP)}?limit=40")
    msgs = r.get("messages", r) if isinstance(r, dict) else r
    if not isinstance(msgs, list):
        return
    for m in msgs:
        if not m.get("fromMe") or m.get("id") in s["handled_cmds"]:
            continue
        vm = re.match(r"^\s*void\s+(\S+)\s*$", m.get("text") or "", re.I)
        if vm:
            s["handled_cmds"].append(m["id"])
            wa(void_company(vm.group(1), s, leads)); continue
        cm = re.match(r"^\s*(ok|skip|edit)\s+(R\d+)\b\s*(.*)$", m.get("text") or "", re.I | re.S)
        if not cm:
            continue
        s["handled_cmds"].append(m["id"])
        verb, rid, rest = cm.group(1).lower(), cm.group(2).upper(), cm.group(3).strip()
        p = s["pending"].get(rid)
        if not p:
            wa(f"{rid}: nothing pending (already done or unknown)."); continue
        base = p["base"]
        if verb == "skip":
            write_log({**base, "rid": rid, "event": "skipped", "category": p["category"]})
            s["pending"].pop(rid); wa(f"✔ {rid} skipped, no reply sent."); continue
        body = rest if verb == "edit" else p["draft"]
        if not body:
            wa(f"{rid}: nothing to send. Use `edit {rid} <text>`."); continue
        sig = signature(s, p["eaccount"])
        full = body.rstrip() + ("\n\nRegards,\n" + sig if sig and "Regards" not in body[-80:] else "")
        subj = p["subject"] if p["subject"].lower().startswith("re:") else "Re: " + p["subject"]
        res = inst("POST", "/emails/reply", {"reply_to_uuid": p["email_id"], "eaccount": p["eaccount"],
                                             "subject": subj, "body": {"html": as_html(full), "text": full}})
        if "ERR" in res:
            wa(f"⚠ {rid} NOT sent — Instantly error {res['ERR']}: {res.get('body','')[:150]}. Still pending, try again.")
            log(f"{rid} send error {res}"); continue
        note = ""
        status = {"NOT_NOW": -1, "REFERRAL": -2}.get(p["category"])
        if status is not None:
            inst("POST", "/leads/update-interest-status", {"lead_email": p["lead"], "interest_value": status})
        if p["category"] == "POSITIVE":
            inst("POST", "/leads/update-interest-status", {"lead_email": p["lead"], "interest_value": 1})
            col = colleagues(p["company_legal"], p["lead"], leads)
            if col:
                inst("POST", "/block-lists-entries/bulk-create", {"bl_values": col})
            note = f"interested; {len(col)} colleagues paused"
        if p["category"] == "NOT_NOW":
            note = "added to Not Now sheet" if add_not_now(p, full, leads) else "NOT added to Not Now sheet (gws failed) - add by hand"
        write_log({**base, "rid": rid, "event": "sent", "category": p["category"], "sent_reply": full, "note": note})
        s["pending"].pop(rid)
        wa(f"✅ {rid} sent to {base['name']} ({base['company']}) from {p['eaccount']}." + (f"\n{note}." if note else ""))
        log(f"{rid} sent {note}")


RELEASES = BASE + "data/scheduled-releases.json"


def run_releases():
    """Paused leads (block-listed) that are due to go back into the campaign: remove their block-list
    entries on the due date and tell WhatsApp. Entries: {due, note, entry_ids, emails, done}."""
    try:
        rel = json.load(open(RELEASES))
    except Exception:
        return
    now = dt.datetime.now(dt.timezone.utc)
    changed = False
    for r in rel:
        if r.get("done") or dt.datetime.fromisoformat(r["due"]) > now:
            continue
        hdr = {k: v for k, v in IH.items() if k.lower() != "content-type"}   # DELETE with a JSON header fails
        bad = [i for i in r["entry_ids"]
               if "ERR" in http("DELETE", f"https://api.instantly.ai/api/v2/block-lists-entries/{i}", None, hdr, 60)]
        if bad:
            log(f"release {r['note']}: {len(bad)} entries failed, retrying next run"); continue
        r["done"] = True; r["released_at"] = f"{dt.datetime.now():%Y-%m-%d %H:%M}"; changed = True
        wa(f"▶️ Released back into the campaign: {r['note']}\n" + "\n".join(r["emails"]))
        log(f"released {r['note']}")
    if changed:
        json.dump(rel, open(RELEASES, "w"), indent=1)


def _credit_watch():
    """OpenRouter low-credit alert to the alert chat (see credit_watch.py).
    Never lets a failure here stop the reply desk."""
    try:
        import credit_watch
        credit_watch.run(env, http, wa, BASE, log)
    except Exception as e:
        log(f"credit_watch error: {e}")


def main():
    lock = open("/tmp/ches_replies.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    s = load_state()
    leads = leads_by_email()
    if "--test-draft" in sys.argv:
        print(json.dumps(draft(next(iter(leads.values())), sys.argv[-1]), indent=1)); return
    try:
        _credit_watch()
        handle_commands(s, leads)
        poll_replies(s, leads)
        run_releases()
    finally:
        s["seen"] = s["seen"][-3000:]
        s["handled_cmds"] = s["handled_cmds"][-500:]
        save_state(s)


if __name__ == "__main__":
    main()
