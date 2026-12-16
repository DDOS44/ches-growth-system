"""Static settings for the CHES tender radar. Change footprint, caps and keywords here only."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
CONFIG = os.path.join(ROOT, "config")
for _d in (DATA, os.path.join(DATA, "pages"), os.path.join(DATA, "runs"), os.path.join(DATA, "backup"), os.path.join(DATA, "outbox"), os.path.join(DATA, "agy_cwd")):
    os.makedirs(_d, exist_ok=True)

STATE_FILE = os.path.join(DATA, "state.json")
HEALTH_FILE = os.path.join(DATA, "health.json")
LOCK_FILE = os.path.join(DATA, "radar.lock")
SOURCES_FILE = os.path.join(CONFIG, "sources.json")
HANDLIST_FILE = os.path.join(CONFIG, "handlist.json")

# ---- Which AI runs the radar ----
# RADAR_LLM=claude (default): Claude Code in headless mode (`claude -p`), signed in on the operator's own Claude account or an API key.
# RADAR_LLM=gemini: the original build, Gemini 4 Hydrogen through the Antigravity CLI (`agy`). Kept so the history in docs/ still runs.
LLM_BACKEND = os.environ.get("RADAR_LLM", "claude").strip().lower()
CLAUDE_BIN = os.environ.get("RADAR_CLAUDE", "claude")
CLAUDE_EXTRA_FLAGS = os.environ.get("RADAR_CLAUDE_FLAGS", "").split()   # e.g. "--bare" on a server that uses ANTHROPIC_API_KEY (skips the account/keychain lookups)
# level (set per job in MODEL_LEVELS below) -> Claude model. Cheap model for labelling, middle model for judging. Change here only.
CLAUDE_MODELS = dict(low=os.environ.get("RADAR_CLAUDE_LOW", "haiku"), medium=os.environ.get("RADAR_CLAUDE_MEDIUM", "sonnet"),
                     high=os.environ.get("RADAR_CLAUDE_HIGH", "sonnet"), xhigh=os.environ.get("RADAR_CLAUDE_XHIGH", "opus"))

# ---- Gemini (agy) ----
AGY = os.environ.get("RADAR_AGY") or os.path.expanduser("~/.gemini/bin/agy")   # only used when RADAR_LLM=gemini
MODEL_FAMILY = "gemini-4-hydrogen"                # 29 Nov 2026 (round 6, S1): Gemini 3.8 Flash retires after 30 Nov. Names from `agy models`: -low, -medium, -high, -xhigh
MODEL_LEVELS = dict(first_pass="medium", critic="medium", critic_long="high", page_pass="medium", job_confirm="low", dedupe="low", vision="medium",
                    scheme="high", discovery_triage="low", discovery_judge="medium", short_titles="low", default="medium")   # level per JOB (the operator: 'don't always use it on high')
CRITIC_HIGH_CHARS = 80000                         # a critic batch whose notice text is longer than this (long RFPs, guidelines) runs on the high level
MODEL = f"{MODEL_FAMILY}-{MODEL_LEVELS['default']}"   # default model name (kept for callers that read C.MODEL)
AGY_CWD = os.path.join(DATA, "agy_cwd")          # empty folder: the model gets no files to wander into
AGY_CALL_TIMEOUT = 900                            # wall-clock watchdog per call (seconds)
MAX_QUOTA_WAIT = 20 * 60                          # never sleep longer than this inside a run; leave items pending instead
CARD_BATCH = 60                                   # 1 Dec 2026 (the operator OK): was 20. S1 smoke test: Hydrogen labelled 60 cards in one call (75.7 s) with the same labels as 20 per call (20/20 identical), type = Flash's on 56/60
CRITIC_BATCH = 3                                  # round 2: full notices go to the critic, so fewer tenders per call (was 8)
CAP_CARDS_PER_RUN = 400                           # 12 Nov: was 150 and left ~116 cards a day unread
CAP_CRITIC_PER_RUN = 40

# ---- WhatsApp / Telegram ----
_WA = os.environ.get("RADAR_WA_URL", "http://127.0.0.1:3001").rstrip("/")   # optional WhatsApp bridge; leave unset to use Telegram + the outbox folder
WA_SEND = _WA + "/send"
WA_DOC = _WA + "/send-document"
WA_HEALTH = _WA + "/health"
JID = os.environ.get("RADAR_WA_JID", "")           # the WhatsApp chat or group that receives the daily message (set in the environment, never in the repo)
MSG_PREFIX = "TENDER RADAR"

# ---- Footprint (stated place only) ----
# Round 2: WHICH states are home / Hindi belt / outside is a CHES fact (config/ches_facts.json 'geography_tiers', the operator 20 Nov night).
# Here only spellings: every canonical state name, its variants (matched as whole words, lower case) and its cities.
STATE_ALIASES = {
    "delhi": ["delhi", "new delhi", "nct of delhi", "delhi ncr", "ncr"],
    "haryana": ["haryana"], "uttar pradesh": ["uttar pradesh", "uttarpradesh"], "rajasthan": ["rajasthan"], "punjab": ["punjab"], "chandigarh": ["chandigarh"],
    "uttarakhand": ["uttarakhand", "uttrakhand", "uttaranchal"], "himachal pradesh": ["himachal pradesh", "himachal"],
    "madhya pradesh": ["madhya pradesh"], "bihar": ["bihar"], "jharkhand": ["jharkhand"], "chhattisgarh": ["chhattisgarh", "chattisgarh", "chhatisgarh"],
    "jammu and kashmir": ["jammu and kashmir", "jammu & kashmir", "j&k", "j & k", "jammu", "kashmir"], "ladakh": ["ladakh"],
    "andhra pradesh": ["andhra pradesh", "andhra"], "telangana": ["telangana", "telengana"], "karnataka": ["karnataka"], "tamil nadu": ["tamil nadu", "tamilnadu"],
    "kerala": ["kerala"], "puducherry": ["puducherry", "pondicherry"], "west bengal": ["west bengal"], "odisha": ["odisha", "orissa"], "assam": ["assam"],
    "arunachal pradesh": ["arunachal pradesh", "arunachal"], "manipur": ["manipur"], "meghalaya": ["meghalaya"], "mizoram": ["mizoram"], "nagaland": ["nagaland"],
    "sikkim": ["sikkim"], "tripura": ["tripura"], "gujarat": ["gujarat"], "maharashtra": ["maharashtra"], "goa": ["goa"],
    "andaman and nicobar": ["andaman", "nicobar"], "lakshadweep": ["lakshadweep"], "dadra and nagar haveli and daman and diu": ["dadra", "nagar haveli", "daman and diu"],
}
STATE_ABBREV = {r"\bU\.\s?P\.?(?![a-z])|\bUP\b(?=[\s,.)\-]|$)": "uttar pradesh"}   # case-sensitive: 'UP' / 'U.P.' (never 'up to', 'set up'); 'MP'/'HP' are left out (Member of Parliament, horsepower)
# A city or district names its state. Matched as whole words. Ambiguous names are left out on purpose (audit 12): Bilaspur (CG + HP), Hamirpur (HP + UP),
# Mandi, Sagar, Puri (common words). Add a city here when a real lead shows it missing (with a golden test).
CITY_STATE = {
    "delhi": ["noida", "greater noida", "ghaziabad"],       # NCR towns count as home (Delhi-NCR) even where they sit in UP
    "haryana": ["gurugram", "gurgaon", "faridabad", "sonipat", "sonepat", "panipat", "ambala", "rohtak", "karnal", "hisar", "jhajjar", "rewari", "bahadurgarh", "kurukshetra", "yamunanagar", "panchkula", "bhiwani", "sirsa", "palwal", "nuh", "mewat"],
    "uttar pradesh": ["lucknow", "kanpur", "varanasi", "agra", "meerut", "prayagraj", "allahabad", "bareilly", "gorakhpur", "aligarh", "moradabad", "saharanpur", "jhansi", "mathura", "bahraich", "ayodhya", "firozabad", "muzaffarnagar", "bhadohi"],
    "rajasthan": ["jaipur", "jodhpur", "udaipur", "ajmer", "kota", "bikaner", "alwar", "bhilwara", "sikar", "bharatpur"],
    "punjab": ["ludhiana", "amritsar", "jalandhar", "patiala", "bathinda", "mohali", "pathankot", "hoshiarpur"],
    "chandigarh": [],
    "uttarakhand": ["dehradun", "haridwar", "nainital", "haldwani", "rishikesh", "roorkee", "almora", "rudrapur"],
    "himachal pradesh": ["shimla", "dharamshala", "kullu", "solan", "kangra", "chamba"],
    "jammu and kashmir": ["srinagar", "anantnag", "baramulla", "kathua", "udhampur"],
    "ladakh": ["leh", "kargil"],
    "madhya pradesh": ["bhopal", "indore", "jabalpur", "gwalior", "ujjain", "jhabua", "dindori", "betul"],
    "west bengal": ["kolkata", "howrah", "siliguri", "durgapur", "asansol"],
    "gujarat": ["ahmedabad", "surat", "vadodara", "rajkot", "gandhinagar"],
    "bihar": ["patna", "gaya", "muzaffarpur", "bhagalpur", "darbhanga"],
    "jharkhand": ["ranchi", "jamshedpur", "dhanbad", "bokaro", "dumka"],
    "chhattisgarh": ["raipur", "durg", "bhilai", "korba"],
    "maharashtra": ["mumbai", "pune", "nagpur", "nashik", "thane", "aurangabad", "jalgaon", "washim"],
    "karnataka": ["bengaluru", "bangalore", "mysuru", "mysore", "mangaluru", "hubli"],
    "tamil nadu": ["chennai", "coimbatore", "madurai", "neyveli"],
    "telangana": ["hyderabad", "warangal"],
    "kerala": ["kochi", "cochin", "thiruvananthapuram", "kozhikode"],
    "odisha": ["bhubaneswar", "cuttack", "mayurbhanj"],
    "assam": ["guwahati", "dibrugarh"],
    "andhra pradesh": ["visakhapatnam", "vijayawada", "guntur"],
}
VALUE_CAP_RS = None                               # 12 Nov: the operator removed the Rs 1.5 crore rule (it came from an old Gemini-era facts file, not from him). Value is shown, never used to reject or downgrade
MIN_DAYS_FOR_LEAD = 3                             # fewer than this = "closing too soon" bucket
MIN_DAYS_FOR_A = 5

# ---- Run gating ----
RUN_AFTER_HOUR = 7
MIN_MINUTES_BETWEEN_ATTEMPTS = 25
MAX_ATTEMPTS_PER_DAY = 4
GAP_NOTE_HOURS = 30
LOCK_STALE_MIN = 180
# ---- EMD (20 Nov, the operator): a small EMD is fine. Listing-stated amount above this drops; at or below is shown tagged.
# Percent / "Ref. Documents" / blank = unknown: kept, tagged "EMD not stated". An EMD found only in the notice tags, never drops.
# An exemption counts only if it names NGOs/societies/trusts (CHES is not an MSME).
EMD_MAX_RS = 50000
MAX_AW_IN_MSG = 4
CADENCE_DAYS = {"daily": 1, "twice_weekly": 3, "weekly": 7}   # 20 Nov (C22): due when days since last OK read >= this (a missed Monday is caught Tuesday)
MAX_PAGE_READS = 12                               # 20 Nov: board leads whose own page + attachment is read per run (plain HTTP, 30 s each)
MAX_FAIL_IN_MSG = 5
MAX_MSG_PARTS = 3
FLAGS_FILE = os.path.join(CONFIG, "radar_flags.json")         # 20 Nov: switches the operator flips without a code edit
# MAX_MSG_PARTS (20 Nov, C27): never more than 3 WhatsApp messages a day; the rest is in the attached day file.
# MAX_FAIL_IN_MSG: 'OBVIOUS NO' one-liners in the message. MAX_AW_IN_MSG: award calls in the message (short lines); the rest in the day file.
# ---- Round 2 (20 Nov night) ----
PAGE_CHUNK_LINES = 60                             # page pass judges EVERY new line, in chunks of this size (audit 4: was a hard cap)
CRITIC_BATCH_CHARS = 250000                       # critic prompt budget per call; fewer tenders per call instead of cutting the notice
CRITIC_NOTICE_MAX_CHARS = 150000                  # one notice above this is shown up to here with a note (argv safety); was 2,500
CARE_SUPPORT_UNTIL = "2026-12-31"                 # the two manual HIV Care & Support Centre leads (UPSACS, HSACS) are tracked by hand until this date
KILL_TURNOVER_MULTIPLE = 5                        # obvious kill: required turnover >= 5 x CHES's best audited year (the operator 20 Nov night)
KILL_STATE_YEARS = 5                              # obvious kill: 5+ years in one state where CHES has no work AND CHES never did that scope anywhere
SHOOT_RATIO = 0.7                                 # 'SHOOT THE SHOT': about 70% or more of parsed criteria met
JOB_CONFIRM_MAX = 10                              # suspected DevNet job ads sent to the Gemini confirmer per run
MAX_HELD_IN_MSG = 3
MAX_LATE_IN_MSG = 4
MAX_LIST_IN_MSG = 5                               # 'GET ON THE LIST' and 'SHOOT THE SHOT' lines in the message
# 16 Nov: a Playwright call hung 26 h and launchd never starts a second copy while one is alive. Every browser call and the whole run now have hard limits.
CHROME_CALL_TIMEOUT = 150                         # seconds, one real-Chrome fetch (child process, killed with its whole tree)
PAGES_STAGE_TIMEOUT = 45 * 60                     # seconds, whole notice-board fetch stage
RUN_MAX_MIN = 150
AGG_STAGE_TIMEOUT = 40 * 60      # round 3: 40 min (wall clock too, see fetch_agg.sweep)                       # 20 Nov (C26): aggregator sweep stage deadline (seconds). RUN_MAX_MIN above = minutes, whole run

# ---- Aggregator keyword sweeps ----
KEYWORDS = ["health awareness", "awareness", "IEC", "community health", "health camp", "health check up", "medical camp", "school health", "HIV", "AIDS", "de addiction",
            "drug abuse", "first aid", "fire safety training", "women empowerment", "child", "adolescent", "senior citizen", "yoga", "wellness", "street play", "nukkad natak",
            "capacity building", "training programme", "NGO", "empanelment", "community mobilization", "sensitization", "behaviour change", "survey", "evaluation", "baseline study",
            "consultancy health", "mental health", "nutrition", "swachhta", "cancer screening", "eye camp", "immunization", "tobacco", "communication campaign", "social welfare",
            "expression of interest", "implementing agency", "outreach", "counselling", "skill development", "anganwadi", "old age home", "disability"]
TD_PAGES = 2
BA_PAGES = 3
FETCH_PAUSE = 1.0
SPPP_DOC_CAP = 40                                  # round 8 item 1: at most this many new SPPP bids have their detail page and PDFs read per run (about 20 s each)
REPORT_V3 = True                                  # round 7 (item 5): reader's report (fixed WhatsApp shape + card PDF). ON since 2 Dec 2026 (the operator approved the sample); v2 code (report_short) stays one week as a fallback, delete it after 9 Dec
REPORT_V2 = True                                   # round 6 (S4): WhatsApp = short text (<= 8 lines) + one-page PDF; the long message is kept in the held file and day file
COMPANY_WATCH_TIMEOUT = 25 * 60                   # round 6 (S3): seconds, whole weekly company-page sweep (no model calls)
CANARY = {"TenderDetail": ("awareness", 10), "BidAssist": ("NGO", 10)}

# ---- Health thresholds ----
BASELINE_RUNS = 7
DROP_RATIO = 0.5
FAIL_DAYS_ALERT = 3                                # round 7 item 7: a failing source shows in the report from day 3 (= retry_rule.SHOW_FROM_DAY); retried daily from day 1
PENDING_FORCE_DAYS = 2

# ---- Message caps ----
MAX_AB_IN_MSG = 6
MAX_C_IN_MSG = 8
MSG_PART_CHARS = 3400
VISION_PASS = True                                # round 9 item 3 (the operator 2 Dec): AI image reading of garbled notices, scoped by tradar/vision_pass.py (Apply / Check leads only)
VISION_DAILY_CAP = 10                             # notices a day
VISION_PAGE_CAP = 8                               # pages per notice, ONE model call each
READ_RETRY = True                                 # round 10 item 2: failed notice reads are retried once a day while the lead is open in Apply / Check (tradar/read_retry.py); stops after 5 days of the same failure
READ_RETRY_SECONDS = 900                          # round 10: time budget of the retry stage per run (a slow network must not hold the whole run); leads not reached are tried the next day
READ_RETRY_CAP = 25                               # leads retried per run (each may fetch a page and a few documents)
OCR_VISION_FALLBACK = False                       # round 2 step F (inline, uncapped): STAYS OFF; round 9 replaced it with the capped, scoped tradar/vision_pass.py. Was: garbled Hindi/Marathi OCR -> Gemini vision read. OFF until the operator approves a live test (NOT VERIFIED agy reads images)
# ---- Step 8b e-procurement (round 2) ----
EPROC_STAGE_TIMEOUT = 45 * 60                     # seconds, whole e-proc stage
EPROC_PORTAL_TIMEOUT = 15 * 60                    # seconds, one portal child process (killed with its tree)
CAP_EPROC_CARDS = 150                             # e-proc cards judged per run (soonest closing first); the rest stay pending; closed-unjudged are logged
SEEN_PRUNE_DAYS = 30                              # seen_cards whose closing date is this many days past are pruned (moved to data/eproc/seen-pruned-<date>.json)
# ---- Round 3 (23 Nov): network, sleep and stage budgets ----
NET_CHECK_HOST = "www.tenderdetail.com"
NET_CHECK_URL = "https://www.tenderdetail.com/"
NET_DNS_TIMEOUT = 30                              # seconds, DNS for the pre-run check
NET_CHECK_TIMEOUT = 30                            # seconds, the one small page of the pre-run check
AGG_REQUEST_TIMEOUT = 45                          # seconds, one aggregator page (curl total limit)
EPROC_REQUEST_TIMEOUT = 90                        # seconds, one e-proc page
SLEEP_GAP_SECONDS = 120                           # a wall-clock jump bigger than this between 10 s ticks = the Mac slept
SLEPT_REQUEST_MARGIN = 60                         # a request that returns this many seconds AFTER its limit (wall clock) = the Mac slept during it
NEAR_MISS_MULTIPLE = 2                            # round 3: a turnover gap counts as a near-miss (shoot the shot) only when the requirement is within 2x of CHES's figure
