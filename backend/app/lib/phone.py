"""One rule for phone numbers: stored and sent as E.164 digits without "+" (SPEC §2)."""

import re


def phone_digits(raw: str) -> str | None:
    """E.164 digits, or None if this can't be a phone number.

    People here write mobile numbers the local way (063 4112233), so those get the 252 code.
    """
    digits = re.sub(r"[\s\-()+]", "", raw)
    if not re.fullmatch(r"[0-9]+", digits):
        return None
    if digits.startswith("00"):
        digits = digits[2:]
    elif re.fullmatch(r"0?6[0-9]{8}", digits):
        digits = "252" + digits.removeprefix("0")
    # A country code never starts with 0.
    return digits if re.fullmatch(r"[1-9][0-9]{7,14}", digits) else None
