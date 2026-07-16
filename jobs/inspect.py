"""Payload inspection: classify a decoded QR string and extract typed fields.

Pure functions, no Django imports (same discipline as decoding.py). Inspection
must never break decoding: any parser error degrades to ("text", None), and a
payload that matches no parser is plain text.

Field dicts are stored as-is on QRResult.fields and rendered by the frontend
through per-language label maps (jobs/i18n.py) — keys here are the contract.
"""

import re
from urllib.parse import parse_qs, unquote, urlsplit

PIX_GUI = "br.gov.bcb.pix"

# Destination-hiding services worth flagging (quishing check).
SHORTENERS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "is.gd",
    "ow.ly",
    "cutt.ly",
    "rebrand.ly",
    "encurtador.com.br",
}


def crc16(data: str) -> str:
    """CRC16-CCITT (poly 0x1021, init 0xFFFF) as 4 uppercase hex chars — EMV §4.7.3."""
    crc = 0xFFFF
    for byte in data.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return f"{crc:04X}"


def _tlv(data: str) -> dict[str, str]:
    """EMV ID(2) + LEN(2) + VALUE(len) records; raises on malformed input."""
    out = {}
    i = 0
    while i < len(data):
        tag, length = data[i : i + 2], int(data[i + 2 : i + 4])
        value = data[i + 4 : i + 4 + length]
        if len(tag) < 2 or len(value) < length:
            raise ValueError("truncated TLV")
        out[tag] = value
        i += 4 + length
    return out


def _parse_pix(payload: str) -> dict | None:
    top = _tlv(payload)
    account = None
    for tag in range(26, 52):  # merchant-account templates
        template = top.get(f"{tag:02d}")
        if template and PIX_GUI in template:
            account = _tlv(template)
            break
    if account is None:
        return None
    fields = {}
    for key, value in (
        ("payee", top.get("59")),
        ("city", top.get("60")),
        ("amount", top.get("54")),
        ("key", account.get("01")),
        ("description", account.get("02")),
    ):
        if value:
            fields[key] = value
    txid = _tlv(top["62"]).get("05") if "62" in top else None
    if txid and txid != "***":
        fields["txid"] = txid
    crc_at = payload.rfind("6304")
    fields["crc_ok"] = (
        crc_at != -1
        and len(payload) == crc_at + 8
        and payload[crc_at + 4 :].upper() == crc16(payload[: crc_at + 4])
    )
    return fields


def _parse_url(payload: str) -> dict | None:
    host = urlsplit(payload).hostname or ""
    if not host:
        return None
    return {
        "domain": host,
        "https": payload.lower().startswith("https://"),
        "shortener": host in SHORTENERS,
        "punycode": not host.isascii() or any(p.startswith("xn--") for p in host.split(".")),
    }


def _unescape(value: str) -> str:
    return re.sub(r"\\(.)", r"\1", value)


def _parse_wifi(payload: str) -> dict | None:
    names = {"S": "ssid", "P": "password", "T": "security", "H": "hidden"}
    fields = {}
    for part in re.split(r"(?<!\\);", payload[5:]):
        key, sep, value = part.partition(":")
        if sep and value and key in names:
            fields[names[key]] = _unescape(value)
    if "ssid" not in fields:
        return None
    if "hidden" in fields:
        fields["hidden"] = fields["hidden"].lower() == "true"
    return fields


def _parse_contact(payload: str) -> dict | None:
    fields = {}
    if payload.upper().startswith("MECARD:"):
        for part in re.split(r"(?<!\\);", payload[7:]):
            key, sep, value = part.partition(":")
            if not (sep and value):
                continue
            if key == "N":
                fields["name"] = " ".join(reversed([p for p in value.split(",") if p]))
            elif key == "TEL":
                fields.setdefault("phone", _unescape(value))
            elif key == "EMAIL":
                fields.setdefault("email", _unescape(value))
            elif key == "ORG":
                fields["org"] = _unescape(value)
        return fields or None
    data = {}
    for line in payload.splitlines():
        key, sep, value = line.partition(":")
        if sep and value.strip():
            data.setdefault(key.split(";")[0].upper(), value.strip())
    name = data.get("FN") or " ".join(reversed([p for p in data.get("N", "").split(";")[:2] if p]))
    for key, value in (
        ("name", name),
        ("phone", data.get("TEL")),
        ("email", data.get("EMAIL")),
        ("org", data.get("ORG")),
    ):
        if value:
            fields[key] = value
    return fields or None


def _parse_email(payload: str) -> dict | None:
    parts = urlsplit(payload)
    if not parts.path:
        return None
    fields = {"email": unquote(parts.path)}
    subject = parse_qs(parts.query).get("subject")
    if subject:
        fields["subject"] = subject[0]
    return fields


def _parse_geo(payload: str) -> dict | None:
    coords = payload[4:].split(";")[0].split(",")[:2]
    if len(coords) != 2:
        return None
    float(coords[0]), float(coords[1])  # must be numbers
    return {"coordinates": f"{coords[0]}, {coords[1]}"}


def _parse_phone(payload: str) -> dict | None:
    number = payload[4:]
    return {"phone": number} if number else None


def _parse_otp(payload: str) -> dict | None:
    # otpauth://totp/Issuer:account?secret=…&issuer=… — never expose the secret.
    label = unquote(urlsplit(payload).path.lstrip("/"))
    issuer_from_label, _, account = label.rpartition(":")
    issuer = parse_qs(urlsplit(payload).query).get("issuer", [issuer_from_label])[0]
    fields = {}
    if issuer:
        fields["issuer"] = issuer
    if account:
        fields["account"] = account
    return fields or {"issuer": "?"}


_PARSERS = (
    ("pix", lambda p: PIX_GUI in p, _parse_pix),
    ("url", lambda p: p.lower().startswith(("http://", "https://")), _parse_url),
    ("wifi", lambda p: p.upper().startswith("WIFI:"), _parse_wifi),
    ("contact", lambda p: p.upper().startswith(("BEGIN:VCARD", "MECARD:")), _parse_contact),
    ("phone", lambda p: p.lower().startswith("tel:"), _parse_phone),
    ("email", lambda p: p.lower().startswith("mailto:"), _parse_email),
    ("geo", lambda p: p.lower().startswith("geo:"), _parse_geo),
    ("otp", lambda p: p.lower().startswith("otpauth://"), _parse_otp),
)


def inspect(payload: str) -> tuple[str, dict | None]:
    for kind, matches, parse in _PARSERS:
        try:
            if matches(payload):
                fields = parse(payload)
                if fields is not None:
                    return kind, fields
        except Exception:
            return "text", None
    return "text", None
