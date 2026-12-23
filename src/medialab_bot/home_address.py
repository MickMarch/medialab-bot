"""Whether an address is one at home. The bot hands the link to everyone who may
use it, so it must never lead to somebody else's copy of the login page."""

import re
from ipaddress import AddressValueError, IPv4Address, IPv4Network

# Home networks, and the range of private networks between one's own devices
# (NordVPN Meshnet, Tailscale).
_HOME = tuple(
    IPv4Network(network)
    for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10")
)
_ADDRESS = re.compile(r"(?:https?://)?(?P<host>[a-z0-9.-]+)(?::\d{1,5})?/?", re.IGNORECASE)
# "gamingpc" and "gamingpc.local". It starts with a letter: browsers read a bare
# number as an address anywhere on the internet.
_NAME = re.compile(r"[a-z][a-z0-9-]*(?:\.(?:local|lan|home\.arpa))?", re.IGNORECASE)
_THIS_COMPUTER = "localhost"


def is_home_address(text: str) -> bool:
    found = _ADDRESS.fullmatch(text.strip())
    if found is None:
        return False
    host = found["host"].lower()
    try:
        address = IPv4Address(host)
    except AddressValueError:
        return host != _THIS_COMPUTER and _NAME.fullmatch(host) is not None
    return any(address in network for network in _HOME)
