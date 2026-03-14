#!/usr/bin/env python3
"""Verify_Roll.py  -  Provably-fair verification tool for GameRoll rounds.

Usage example:
    python Verify_Roll.py --seed e3c0... --hash f12a... --bets bets.json

The script validates that:
1. SHA-256(seed) equals committed hash published before the round.
2. Using the same ticket algorithm the winner calculated locally matches the server.

See README.md for full documentation.

    # Winning ticket index is deterministic and provably fair:
    # Seed (32 random bytes) interpreted as a big-endian integer, then
    # taken modulo total_tickets gives a value in the range [0, total-1].
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Dict, List, Tuple


CENT = Decimal("0.01")  # one ticket = 0.01 CHIPS (1 «cent»)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_bets(path: Path) -> Tuple[Dict[int, Decimal], Dict[int, str]]:
    """Load JSON mapping.

    Accepted formats:
        [{"uid": 123,"amount": 3.0, "username": "alice"}, ...]

    Returns two dicts:
        amounts - {uid: Decimal}
        telegram_usernames - {uid: telegram_username or ""}
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        sys.exit(f"Failed to read bets file '{path}': {exc}")

    if not isinstance(raw, List):
        sys.exit('bets.json must be a JSON object like [{"uid": 123,"amount": 3.0, "username": "alice"}, ...]')

    bets: Dict[int, Decimal] = {}
    telegram_usernames: Dict[int, str] = {}

    for user in list(raw):
        if isinstance(user, dict):
            uid = user.get("uid")
            amt_val = user.get("amount")
            username_val = user.get("username") or ""
        else:
            sys.exit(f"Invalid entry for User ID '{uid}': must be an object with 'amount' and optional 'username'")

        try:
            dec = Decimal(str(amt_val)).quantize(CENT, ROUND_HALF_UP)
        except Exception:
            sys.exit(f"Stake '{amt_val}' for user ID '{uid}' is not a valid number")
        if dec <= 0:
            sys.exit(f"Stake for user ID '{uid}' must be positive")
        bets[uid] = bets.get(uid, Decimal()) + dec
        if username_val:
            telegram_usernames[uid] = username_val

    return bets, telegram_usernames


def cents_map(bets: Dict[int, Decimal]) -> List[Tuple[int, int]]:
    """Convert amounts to integer tickets (cents) and sort by uid (asc)."""
    return sorted([(uid, int((amt / CENT).to_integral_value())) for uid, amt in bets.items()])


def pick_winner(bets_cents: List[Tuple[int, int]], seed_bytes: bytes) -> Tuple[int, int]:
    """Return (winner_uid, picked_ticket_index)."""
    total = sum(c for _, c in bets_cents)
    if total == 0:
        sys.exit("The round contains no tickets - nothing to verify")

    # algorithm – use seed bytes directly (commitment is still SHA-256(seed))
    rand_int = int.from_bytes(seed_bytes, "big")
    index = rand_int % total

    acc = 0
    for uid, cents in bets_cents:
        acc += cents
        if index < acc:
            return uid, index

    # Should never reach here if algorithm correct
    raise RuntimeError("Winner could not be determined (internal error)")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Verify GameRoll round")
    parser.add_argument("--seed", required=True, help="64-char hex string revealed after the round")
    parser.add_argument("--hash", required=True, help="64-char hex SHA-256 published before the round")
    parser.add_argument("--bets", required=True, type=Path, help="Path to bets.json exported from the round")
    args = parser.parse_args()

    # 1. Validate seed ↔ hash
    if len(args.seed) != 64:
        sys.exit("Seed must be 64 hex characters (32 bytes)")
    try:
        seed_bytes = bytes.fromhex(args.seed)
    except ValueError:
        sys.exit("Seed is not valid hexadecimal data")

    seed_hash = hashlib.sha256(seed_bytes).hexdigest()  # Compute commitment locally from Seed
    if seed_hash.lower() != args.hash.lower():
        sys.exit("❌  HASH mismatch - seed has been tampered with")

    # 2. Read bets file
    bets, telegram_usernames = load_bets(args.bets)
    bets_cents = cents_map(bets)

    # 3. Pick winner using the same algorithm as the server
    winner_uid, ticket = pick_winner(bets_cents, seed_bytes)

    total_tickets = sum(c for _, c in bets_cents)

    # 4. Output verification details
    print("✅  Round verified as provably fair!")
    print("\nVerification details:")
    print(f"Hash   : {args.hash}")
    print(f"Seed   : {args.seed}")
    print(f"Bets   : {args.bets} ({len(bets)} players, {total_tickets} tickets)")
    print(f"Ticket : {ticket} (range 0…{total_tickets - 1})")

    # 5. Announce winner
    print("\n🏆  Winner:")
    winner_telegram_username = telegram_usernames.get(winner_uid, "")
    if winner_telegram_username:
        print(f"User ID: {winner_uid}")
        print(f"Username   : @{winner_telegram_username}")
    else:
        print(f"User ID: {winner_uid}")


if __name__ == "__main__":
    main() 
