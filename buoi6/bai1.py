def summarize_valid_events(users, events, blacklist_ips):
    user_tier = {}
    for user in users:
        user_tier[user["uid"]] = user["tier"]

    blocked_ips = set(blacklist_ips)

    tier_rev = {}
    tier_users = {}
    skipped = 0

    for event in events:
        uid = event["uid"]
        ip = event["ip"]

        if ip in blocked_ips or uid not in user_tier:
            skipped += 1
            continue

        tier = user_tier[uid]

        if tier not in tier_rev:
            tier_rev[tier] = 0
        tier_rev[tier] += event["amount"]

        if tier not in tier_users:
            tier_users[tier] = set()
        tier_users[tier].add(uid)

    tier_cnt = {}
    for tier in tier_users:
        tier_cnt[tier] = len(tier_users[tier])

    return tier_rev, tier_cnt, skipped


if __name__ == "__main__":
    users = [
        {"uid": "U1", "tier": "GOLD"},
        {"uid": "U2", "tier": "SILVER"},
        {"uid": "U3", "tier": "GOLD"},
        {"uid": "U4", "tier": "SILVER"},
    ]

    events = [
        {"uid": "U1", "ip": "10.0.0.1", "amount": 500000},
        {"uid": "U1", "ip": "10.0.0.1", "amount": 300000},
        {"uid": "U2", "ip": "10.0.0.9", "amount": 900000},
        {"uid": "U3", "ip": "10.0.0.2", "amount": 400000},
        {"uid": "U9", "ip": "10.0.0.3", "amount": 200000},
        {"uid": "U4", "ip": "10.0.0.4", "amount": 600000},
    ]

    blacklist_ips = ["10.0.0.9", "10.0.0.8"]

    tier_rev, tier_cnt, skipped = summarize_valid_events(
        users, events, blacklist_ips
    )

    print("tier_rev =", tier_rev)
    print("tier_cnt =", tier_cnt, "| skipped =", skipped)
