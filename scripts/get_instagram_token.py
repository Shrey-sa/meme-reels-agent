"""
Turns the short-lived token from Meta's Graph API Explorer into the two values
the agent needs: IG_USER_ID and a long-lived IG_ACCESS_TOKEN (a Page token,
which normally does not expire).

Usage:
    python scripts/get_instagram_token.py APP_ID APP_SECRET SHORT_LIVED_USER_TOKEN

See README.md, step 3, for where each value comes from.
"""
import sys

import requests

V = "v25.0"
G = f"https://graph.facebook.com/{V}"


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        raise SystemExit(1)
    app_id, app_secret, short_token = sys.argv[1:]

    r = requests.get(f"{G}/oauth/access_token", params={
        "grant_type": "fb_exchange_token", "client_id": app_id,
        "client_secret": app_secret, "fb_exchange_token": short_token}, timeout=30).json()
    if "access_token" not in r:
        raise SystemExit(f"Could not exchange token: {r}")
    long_user = r["access_token"]
    print("✓ Got a long-lived user token")

    pages = requests.get(f"{G}/me/accounts", params={
        "fields": "name,access_token,instagram_business_account{id,username}",
        "access_token": long_user}, timeout=30).json()
    if "data" not in pages:
        raise SystemExit(f"Could not list your Facebook Pages: {pages}")

    found = False
    for p in pages["data"]:
        ig = p.get("instagram_business_account")
        if not ig:
            print(f"  - Page '{p['name']}' has no Instagram professional account linked")
            continue
        found = True
        info = requests.get(f"{G}/debug_token", params={
            "input_token": p["access_token"], "access_token": f"{app_id}|{app_secret}"}, timeout=30).json()
        exp = (info.get("data") or {}).get("expires_at", "?")
        print(f"\nPage: {p['name']}  ->  Instagram: @{ig.get('username')}")
        print(f"  token expires: {'never' if exp == 0 else exp}")
        print("\nAdd these as GitHub Secrets:\n")
        print(f"IG_USER_ID={ig['id']}")
        print(f"IG_ACCESS_TOKEN={p['access_token']}")
    if not found:
        raise SystemExit("\nNo Page with a linked Instagram professional account was found. "
                         "Link your Instagram account to a Facebook Page first (README step 2).")


if __name__ == "__main__":
    main()
