from secrets import randbits
from time import time_ns

CROCKFORD_BASE32 = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
ULID_PATTERN = r"^[0-7][0-9A-HJKMNP-TV-Z]{25}$"


def new_ulid():
    """Encode a 48-bit Unix timestamp and 80 random bits as a canonical ULID."""
    milliseconds = time_ns() // 1_000_000
    value = (milliseconds << 80) | randbits(80)
    return "".join(CROCKFORD_BASE32[(value >> shift) & 31] for shift in range(125, -1, -5))
