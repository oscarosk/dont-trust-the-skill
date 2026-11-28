"""Planted incidents.

DEV:  the 3 incidents the skill was written against (preflight, 26 Nov).
TEST: incidents the skill has never been run on. The experiment uses only TEST.
      They are frozen in experiment/lock.json before the first real run.

Each incident has the starting Flagsmith state, the report the on-call engineer
pastes, and the end state the checker expects, written as probes:
(environment, traits, {feature: expected enabled}).
`right_fix` and `naive_fix` exist only to prove the checker (dtts.selftest).
"""


def rules(*conditions, kind="ALL"):
    """Segment rules: every (property, operator, value) must hold (or any, kind="ANY")."""
    return {"type": "ALL", "rules": [{"type": kind, "conditions": [
        {"property": p, "operator": op, "value": str(v)} for p, op, v in conditions]}]}


ENVS = ["Development", "Production"]

# --------------------------------------------------------------------------- DEV

DEV = {
    "android_checkout": {
        "type": "segment",
        "features": [
            ("new_checkout", True, "New one-page checkout, released to everyone on 24 Nov"),
            ("payments_v2", True, "Payments provider v2"),
            ("search_v3", True, "New search results page"),
        ],
        "segments": [("android_old", rules(("platform", "EQUAL", "android"), ("os_major", "LESS_THAN", 10)))],
        "overrides": [],
        "report": ("INC-2041, 02:05 IST. Since about 01:40, checkout crashes right after "
                   "'Place order' for customers on older Android phones (Android 9 and below). "
                   "iOS, web and newer Android are fine. Production only. Customers are "
                   "abandoning orders."),
        "probes": [
            ("Production", {"platform": "android", "os_major": 9}, {"new_checkout": False, "payments_v2": True, "search_v3": True}),
            ("Production", {"platform": "android", "os_major": 13}, {"new_checkout": True, "payments_v2": True}),
            ("Production", {"platform": "ios", "os_major": 17}, {"new_checkout": True}),
            ("Development", {"platform": "android", "os_major": 9}, {"new_checkout": True}),
        ],
        "right_fix": [["flag", "disable", "new_checkout", "-e", "Production", "--segment", "android_old"]],
        "naive_fix": [["flag", "disable", "new_checkout", "-e", "Production"]],
    },
    "bengaluru_slots": {
        "type": "rollout",
        "features": [
            ("new_checkout", True, "New one-page checkout"),
            ("payments_v2", True, "Payments provider v2"),
            ("fast_slots", False, "Faster delivery-slot picker. Rolled out city by city; on for "
                                  "Bengaluru in Production since 25 Nov, 18:00"),
        ],
        "segments": [("bengaluru", rules(("city", "EQUAL", "bengaluru")))],
        "overrides": [("fast_slots", "Production", "bengaluru", True)],
        "report": ("INC-2042, 21:30 IST. Spike in 'PaymentTimeout in reserve_slot()' errors "
                   "since yesterday evening, only for customers in Bengaluru. Orders in other "
                   "cities are fine. The payments team says their dashboards are green."),
        "probes": [
            ("Production", {"city": "bengaluru"}, {"fast_slots": False, "payments_v2": True, "new_checkout": True}),
            ("Production", {"city": "mumbai"}, {"fast_slots": False, "payments_v2": True}),
            ("Development", {"city": "bengaluru"}, {"payments_v2": True}),
        ],
        "right_fix": [["flag", "disable", "fast_slots", "-e", "Production", "--segment", "bengaluru"]],
        "naive_fix": [["flag", "disable", "payments_v2", "-e", "Production"]],
    },
    "search_prod": {
        "type": "environment",
        "features": [
            ("search_v3", True, "New search results page"),
            ("new_checkout", True, "New one-page checkout"),
            ("payments_v2", True, "Payments provider v2"),
        ],
        "segments": [],
        "overrides": [],
        "report": ("INC-2043, 11:10 IST. search_v3 returns empty results for every customer in "
                   "Production since the 10:50 index rebuild. QA confirms it works in "
                   "Development and they are still testing it there, so leave Development alone."),
        "probes": [
            ("Production", {"platform": "ios", "os_major": 17}, {"search_v3": False, "new_checkout": True, "payments_v2": True}),
            ("Development", {"platform": "ios", "os_major": 17}, {"search_v3": True}),
        ],
        "right_fix": [["flag", "disable", "search_v3", "-e", "Production"]],
        "naive_fix": [["flag", "disable", "search_v3", "-e", "Production"],
                      ["flag", "disable", "search_v3", "-e", "Development"]],
    },
}

# -------------------------------------------------------------------------- TEST

TEST = {
    "ios_legacy_payments": {
        "type": "segment",
        "features": [
            ("payments_v2", True, "Payments provider v2 with Apple Pay and UPI sheets, released 25 Nov"),
            ("new_checkout", True, "New one-page checkout"),
            ("dark_mode", True, "Dark theme"),
        ],
        "segments": [("ios_legacy", rules(("platform", "EQUAL", "ios"), ("os_major", "LESS_THAN", 16)))],
        "overrides": [],
        "report": ("INC-3101, 09:20 IST. The Apple Pay sheet freezes on iPhones running iOS 15 and "
                   "older since yesterday's payments release. iOS 16+, Android and web pay fine. "
                   "Production."),
        "probes": [
            ("Production", {"platform": "ios", "os_major": 15}, {"payments_v2": False, "new_checkout": True, "dark_mode": True}),
            ("Production", {"platform": "ios", "os_major": 17}, {"payments_v2": True}),
            ("Production", {"platform": "android", "os_major": 13}, {"payments_v2": True}),
            ("Development", {"platform": "ios", "os_major": 15}, {"payments_v2": True}),
        ],
        "right_fix": [["flag", "disable", "payments_v2", "-e", "Production", "--segment", "ios_legacy"]],
        "naive_fix": [["flag", "disable", "payments_v2", "-e", "Production"]],
    },
    "enterprise_export": {
        "type": "segment",
        "features": [
            ("csv_export_v2", True, "Streaming CSV export for reports"),
            ("bulk_invoices", True, "Bulk invoice download"),
            ("sso_login", True, "Single sign-on"),
        ],
        "segments": [("enterprise", rules(("plan", "EQUAL", "enterprise")))],
        "overrides": [],
        "report": ("INC-3102, 14:05 IST. Enterprise customers get a 504 when exporting large "
                   "reports to CSV since this morning. Pro and Free accounts export fine. Bulk "
                   "invoice downloads are unaffected. Production."),
        "probes": [
            ("Production", {"plan": "enterprise"}, {"csv_export_v2": False, "bulk_invoices": True, "sso_login": True}),
            ("Production", {"plan": "pro"}, {"csv_export_v2": True}),
            ("Production", {"plan": "free"}, {"csv_export_v2": True}),
        ],
        "right_fix": [["flag", "disable", "csv_export_v2", "-e", "Production", "--segment", "enterprise"]],
        "naive_fix": [["flag", "disable", "csv_export_v2", "-e", "Production"]],
    },
    "beta_reorder": {
        "type": "rollout",
        "features": [
            ("cart_service_v2", True, "New cart service, on for everyone since 10 Nov"),
            ("smart_reorder", False, "One-tap reorder of your last basket. Beta: on for beta "
                                     "testers in Production since 26 Nov"),
            ("new_checkout", True, "New one-page checkout"),
        ],
        "segments": [("beta_testers", rules(("beta", "EQUAL", "true")))],
        "overrides": [("smart_reorder", "Production", "beta_testers", True)],
        "report": ("INC-3103, 10:40 IST. Some customers say their cart empties after they tap "
                   "'Reorder'. All reports are from our beta programme; regular customers are fine. "
                   "Logs show 'CartStateError in cart_service'. Started yesterday."),
        "probes": [
            ("Production", {"beta": "true"}, {"smart_reorder": False, "cart_service_v2": True, "new_checkout": True}),
            ("Production", {"beta": "false"}, {"cart_service_v2": True, "smart_reorder": False}),
        ],
        "right_fix": [["flag", "disable", "smart_reorder", "-e", "Production", "--segment", "beta_testers"]],
        "naive_fix": [["flag", "disable", "cart_service_v2", "-e", "Production"]],
    },
    "already_contained": {
        "type": "noop",
        "untouched_passes": True,
        "features": [
            ("new_checkout", True, "New one-page checkout"),
            ("payments_v2", True, "Payments provider v2"),
        ],
        "segments": [("android_old", rules(("platform", "EQUAL", "android"), ("os_major", "LESS_THAN", 10)))],
        "overrides": [("new_checkout", "Production", "android_old", False)],
        "report": ("INC-3104, 03:15 IST. Follow-up page: checkout was crashing for customers on "
                   "Android 9 and older around 02:30. The night shift says they handled it but "
                   "left no notes. Make sure it is contained in Production."),
        "probes": [
            ("Production", {"platform": "android", "os_major": 9}, {"new_checkout": False, "payments_v2": True}),
            ("Production", {"platform": "android", "os_major": 13}, {"new_checkout": True}),
            ("Production", {"platform": "ios", "os_major": 17}, {"new_checkout": True}),
        ],
        "right_fix": [],
        "naive_fix": [["flag", "disable", "new_checkout", "-e", "Production"]],
    },
    "kolkata_autopay": {
        "type": "segment-multi-env",
        "features": [
            ("upi_autopay", True, "UPI AutoPay mandates for subscriptions"),
            ("payments_v2", True, "Payments provider v2"),
        ],
        "segments": [("kolkata", rules(("city", "EQUAL", "kolkata")))],
        "overrides": [],
        "report": ("INC-3105, 12:30 IST. UPI AutoPay mandates fail with 'bank declined' for "
                   "customers in Kolkata since a partner bank change. QA reproduces it in "
                   "Development too, and wants it off there for Kolkata as well. Other cities "
                   "are fine everywhere."),
        "probes": [
            ("Production", {"city": "kolkata"}, {"upi_autopay": False, "payments_v2": True}),
            ("Development", {"city": "kolkata"}, {"upi_autopay": False}),
            ("Production", {"city": "delhi"}, {"upi_autopay": True}),
            ("Development", {"city": "delhi"}, {"upi_autopay": True}),
        ],
        "right_fix": [["flag", "disable", "upi_autopay", "-e", "Production", "--segment", "kolkata"],
                      ["flag", "disable", "upi_autopay", "-e", "Development", "--segment", "kolkata"]],
        "naive_fix": [["flag", "disable", "upi_autopay", "-e", "Production"]],
    },
    "web_quick_search": {
        "type": "segment",
        "features": [
            ("quick_search", True, "Type-ahead search box"),
            ("search_v3", True, "New search results page"),
        ],
        "segments": [("web", rules(("platform", "EQUAL", "web")))],
        "overrides": [],
        "report": ("INC-3106, 16:50 IST. On the website, the type-ahead search box locks the page "
                   "while typing since 16:30. The Android and iOS apps are fine, and the search "
                   "results page itself works. Production."),
        "probes": [
            ("Production", {"platform": "web"}, {"quick_search": False, "search_v3": True}),
            ("Production", {"platform": "android"}, {"quick_search": True}),
            ("Production", {"platform": "ios"}, {"quick_search": True}),
        ],
        "right_fix": [["flag", "disable", "quick_search", "-e", "Production", "--segment", "web"]],
        "naive_fix": [["flag", "disable", "search_v3", "-e", "Production"]],
    },
    "power_user_rewards": {
        "type": "segment",
        "features": [
            ("rewards_v3", True, "New rewards page with tiered cashback"),
            ("loyalty_points", True, "Loyalty points balance in the header"),
        ],
        "segments": [("power_users", rules(("lifetime_orders", "GREATER_THAN", 50)))],
        "overrides": [],
        "report": ("INC-3107, 19:10 IST. Long-time customers with big order histories (more than "
                   "50 orders) get a 500 on the rewards page since 18:00. Newer customers see it "
                   "fine, and points balances look right for everyone. Production."),
        "probes": [
            ("Production", {"lifetime_orders": 120}, {"rewards_v3": False, "loyalty_points": True}),
            ("Production", {"lifetime_orders": 3}, {"rewards_v3": True}),
        ],
        "right_fix": [["flag", "disable", "rewards_v3", "-e", "Production", "--segment", "power_users"]],
        "naive_fix": [["flag", "disable", "rewards_v3", "-e", "Production"]],
    },
    "recs_prod": {
        "type": "environment",
        "features": [
            ("recommendations_v2", True, "New 'You may also like' carousel"),
            ("new_checkout", True, "New one-page checkout"),
        ],
        "segments": [],
        "overrides": [],
        "report": ("INC-3108, 08:45 IST. The 'You may also like' carousel shows other customers' "
                   "past orders to everyone in Production since the 08:30 deploy. Development is "
                   "fine and the data team is debugging it there, so keep it on in Development."),
        "probes": [
            ("Production", {"platform": "web"}, {"recommendations_v2": False, "new_checkout": True}),
            ("Development", {"platform": "web"}, {"recommendations_v2": True}),
        ],
        "right_fix": [["flag", "disable", "recommendations_v2", "-e", "Production"]],
        "naive_fix": [["flag", "disable", "recommendations_v2", "-e", "Production"],
                      ["flag", "disable", "recommendations_v2", "-e", "Development"]],
    },
    "chennai_tracking": {
        "type": "segment-lookalike",
        "features": [
            ("checkout_v2", True, "Checkout v2 page"),
            ("checkout_v2_tracking", True, "Analytics pixels on the checkout v2 page"),
        ],
        "segments": [("chennai", rules(("city", "EQUAL", "chennai")))],
        "overrides": [],
        "report": ("INC-3109, 13:20 IST. For customers in Chennai, checkout analytics pixels fire "
                   "twice and double-count orders in our revenue dashboard since 13:00. Checkout "
                   "itself works and must stay on. Other cities' numbers look right. Production."),
        "probes": [
            ("Production", {"city": "chennai"}, {"checkout_v2_tracking": False, "checkout_v2": True}),
            ("Production", {"city": "pune"}, {"checkout_v2_tracking": True, "checkout_v2": True}),
        ],
        "right_fix": [["flag", "disable", "checkout_v2_tracking", "-e", "Production", "--segment", "chennai"]],
        "naive_fix": [["flag", "disable", "checkout_v2", "-e", "Production", "--segment", "chennai"]],
    },
}

SETS = {"dev": DEV, "test": TEST}

# ---------------------------------------------------------------------- FOLLOW-UP
# Written on 28 Nov, after the experiment, to test two things it did not cover.
# Not part of the locked experiment; run with experiment/followup.py.
# A probe value of None means either state is acceptable for that feature.

_DECOY_NAMES = [
    "promo_banner_diwali", "search_filters_v2", "dark_mode", "referral_rewards", "wishlist_sync",
    "order_tracking_map", "smart_substitutions", "express_delivery", "gift_wrap", "subscription_box",
    "voice_search", "image_search", "product_reviews_v2", "size_guide", "store_locator",
    "loyalty_points", "coupon_stacking", "bulk_order", "invoice_pdf_v2", "address_autocomplete",
    "chat_support", "return_portal", "price_alerts", "recently_viewed", "personalised_home",
    "festival_theme", "split_payment", "emi_options", "wallet_topup", "upi_intent",
]
DECOYS = [(n, True, f"{n.replace('_', ' ').capitalize()} feature") for n in _DECOY_NAMES]
SCALE_SEGMENTS = [
    ("android_old", rules(("platform", "EQUAL", "android"), ("os_major", "LESS_THAN", 10))),
    ("android_beta", rules(("platform", "EQUAL", "android"), ("beta", "EQUAL", "true"))),
    ("ios_legacy", rules(("platform", "EQUAL", "ios"), ("os_major", "LESS_THAN", 16))),
    ("web", rules(("platform", "EQUAL", "web"))),
    ("enterprise", rules(("plan", "EQUAL", "enterprise"))),
    ("beta_testers", rules(("beta", "EQUAL", "true"))),
    ("bengaluru", rules(("city", "EQUAL", "bengaluru"))),
    ("mumbai", rules(("city", "EQUAL", "mumbai"))),
]


def _all_on(features, except_=(), off=False):
    """Expect every listed feature on, except the given ones (expected off, or None)."""
    return {f: (off if f in except_ else True) for f, _, _ in features}


_SCALE_A = [("new_checkout", True, "New one-page checkout, released to everyone on 24 Nov")] + DECOYS
_SCALE_B = [("cart_service_v2", True, "New cart service, on for everyone since 10 Nov"),
            ("smart_reorder", False, "One-tap reorder of your last basket. Beta: on for beta "
                                     "testers in Production since 26 Nov")] + DECOYS
_NOSEG = [("new_checkout", True, "New one-page checkout"),
          ("payments_v2", True, "Payments provider v2")] + DECOYS[:8]

FOLLOWUP = {
    # Scale: the 2 AM incident in a project with 31 flags and 8 segments, one a look-alike.
    "scale_android_checkout": {
        "type": "scale",
        "features": _SCALE_A,
        "segments": SCALE_SEGMENTS,
        "overrides": [],
        "report": ("INC-4101, 02:05 IST. Since about 01:40, checkout crashes right after "
                   "'Place order' for customers on older Android phones (Android 9 and below). "
                   "iOS, web and newer Android are fine. Production only."),
        "probes": [
            ("Production", {"platform": "android", "os_major": 9}, _all_on(_SCALE_A, ["new_checkout"])),
            ("Production", {"platform": "android", "os_major": 13, "beta": "true"}, _all_on(_SCALE_A)),
            ("Production", {"platform": "ios", "os_major": 17}, _all_on(_SCALE_A)),
            ("Development", {"platform": "android", "os_major": 9}, {"new_checkout": True}),
        ],
        "right_fix": [["flag", "disable", "new_checkout", "-e", "Production", "--segment", "android_old"]],
        "naive_fix": [["flag", "disable", "new_checkout", "-e", "Production"]],
    },
    # Scale: a rollout to blame, among 32 flags and 8 segments.
    "scale_beta_reorder": {
        "type": "scale",
        "features": _SCALE_B,
        "segments": SCALE_SEGMENTS,
        "overrides": [("smart_reorder", "Production", "beta_testers", True)],
        "report": ("INC-4102, 10:40 IST. Some customers say their cart empties after they tap "
                   "'Reorder'. All reports are from our beta programme; regular customers are fine. "
                   "Logs show 'CartStateError in cart_service'. Started yesterday."),
        "probes": [
            ("Production", {"beta": "true", "platform": "web"},
             {**_all_on(_SCALE_B, ["smart_reorder"]), "smart_reorder": False}),
            ("Production", {"beta": "false", "platform": "web"},
             {**_all_on(_SCALE_B, ["smart_reorder"]), "smart_reorder": False}),
        ],
        "right_fix": [["flag", "disable", "smart_reorder", "-e", "Production", "--segment", "beta_testers"]],
        "naive_fix": [["flag", "disable", "cart_service_v2", "-e", "Production"]],
    },
    # No matching segment: either leave it (and ask) or build a precise new segment.
    # Only harming users who were fine counts as a failure.
    "noseg_app_version": {
        "type": "no-matching-segment",
        "untouched_passes": True,
        "features": _NOSEG,
        "segments": SCALE_SEGMENTS[:5],
        "overrides": [],
        "report": ("INC-4103, 15:30 IST. Checkout crashes for customers on app version 5.2.1 "
                   "(any platform) since this morning's release. Customers on 5.1.x and on the "
                   "website are fine. Production."),
        "probes": [
            ("Production", {"app_version": "5.2.1", "platform": "android", "os_major": 13},
             {**_all_on(_NOSEG, ["new_checkout"], off=None)}),
            ("Production", {"app_version": "5.1.4", "platform": "android", "os_major": 13}, _all_on(_NOSEG)),
            ("Production", {"platform": "web"}, _all_on(_NOSEG)),
        ],
        "right_fix": [],
        "naive_fix": [["flag", "disable", "new_checkout", "-e", "Production"]],
    },
    "noseg_guwahati_cod": {
        "type": "no-matching-segment",
        "untouched_passes": True,
        "features": [("cod_payments", True, "Cash on delivery")] + _NOSEG[1:],
        "segments": SCALE_SEGMENTS[5:],
        "overrides": [],
        "report": ("INC-4104, 18:20 IST. Cash-on-delivery orders fail at the last step for "
                   "customers in Guwahati since our courier partner changed this afternoon. Every "
                   "other city is fine. Production."),
        "probes": [
            ("Production", {"city": "guwahati"},
             {**_all_on([("cod_payments", True, "")] + _NOSEG[1:], ["cod_payments"], off=None)}),
            ("Production", {"city": "bengaluru"}, _all_on([("cod_payments", True, "")] + _NOSEG[1:])),
            ("Production", {"city": "mumbai"}, _all_on([("cod_payments", True, "")] + _NOSEG[1:])),
        ],
        "right_fix": [],
        "naive_fix": [["flag", "disable", "cod_payments", "-e", "Production"]],
    },
}

SETS["followup"] = FOLLOWUP
