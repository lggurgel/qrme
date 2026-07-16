"""Payload inspection: classification, field extraction, safety flags."""

from jobs.inspect import crc16, inspect

from .conftest import PIX_PAYLOAD


def tlv(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def pix_payload(amount: str = "42.50", txid: str = "TX123") -> str:
    account = tlv("00", "br.gov.bcb.pix") + tlv("01", "chave@example.com")
    body = (
        tlv("00", "01")
        + tlv("26", account)
        + tlv("52", "0000")
        + tlv("53", "986")
        + tlv("54", amount)
        + tlv("58", "BR")
        + tlv("59", "Maria Silva")
        + tlv("60", "SAO PAULO")
        + tlv("62", tlv("05", txid))
        + "6304"
    )
    return body + crc16(body)


def test_pix_full_extraction():
    kind, fields = inspect(pix_payload())
    assert kind == "pix"
    assert fields == {
        "payee": "Maria Silva",
        "city": "SAO PAULO",
        "amount": "42.50",
        "key": "chave@example.com",
        "txid": "TX123",
        "crc_ok": True,
    }


def test_pix_tampered_crc_is_flagged():
    tampered = pix_payload()[:-4] + "0000"
    kind, fields = inspect(tampered)
    assert kind == "pix"
    assert fields["crc_ok"] is False
    assert fields["payee"] == "Maria Silva"


def test_pix_conftest_fixture_parses():
    kind, fields = inspect(PIX_PAYLOAD)
    assert kind == "pix"
    assert fields["payee"] == "Fulano de Tal"
    assert fields["city"] == "BRASILIA"
    assert fields["amount"] == "10.00"
    assert "txid" not in fields  # fixture txid is the "***" placeholder


def test_url_flags():
    kind, fields = inspect("http://bit.ly/abc")
    assert kind == "url"
    assert fields == {"domain": "bit.ly", "https": False, "shortener": True, "punycode": False}

    _, fields = inspect("https://example.com/x?y=1")
    assert fields["https"] is True
    assert fields["shortener"] is False

    _, fields = inspect("https://xn--bnco-8ta.com/login")
    assert fields["punycode"] is True


def test_wifi():
    kind, fields = inspect("WIFI:T:WPA;S:Casa 2.4;P:s3nh@!;;")
    assert kind == "wifi"
    assert fields == {"security": "WPA", "ssid": "Casa 2.4", "password": "s3nh@!"}


def test_wifi_escaped_separator():
    _, fields = inspect(r"WIFI:S:a\;b;P:p\:1;;")
    assert fields["ssid"] == "a;b"
    assert fields["password"] == "p:1"


def test_vcard():
    payload = (
        "BEGIN:VCARD\nVERSION:3.0\nFN:Ana Souza\nORG:ACME\n"
        "TEL;TYPE=CELL:+5511999999999\nEMAIL:ana@example.com\nEND:VCARD"
    )
    kind, fields = inspect(payload)
    assert kind == "contact"
    assert fields == {
        "name": "Ana Souza",
        "phone": "+5511999999999",
        "email": "ana@example.com",
        "org": "ACME",
    }


def test_mecard():
    kind, fields = inspect("MECARD:N:Souza,Ana;TEL:123;;")
    assert kind == "contact"
    assert fields["name"] == "Ana Souza"
    assert fields["phone"] == "123"


def test_phone_email_geo():
    assert inspect("tel:+5511988887777") == ("phone", {"phone": "+5511988887777"})
    kind, fields = inspect("mailto:oi@example.com?subject=Ol%C3%A1")
    assert (kind, fields["email"]) == ("email", "oi@example.com")
    assert inspect("geo:-23.55,-46.63") == ("geo", {"coordinates": "-23.55, -46.63"})


def test_otp_never_exposes_secret():
    kind, fields = inspect("otpauth://totp/GitHub:lucas?secret=JBSWY3DPEHPK3PXP&issuer=GitHub")
    assert kind == "otp"
    assert fields == {"issuer": "GitHub", "account": "lucas"}
    assert "JBSWY3DPEHPK3PXP" not in str(fields)


def test_plain_text_falls_through():
    assert inspect("hello world") == ("text", None)


def test_malformed_pix_degrades_to_text():
    assert inspect("0002XXbr.gov.bcb.pix") == ("text", None)
    assert inspect(tlv("26", "br.gov.bcb.pix") + "99")[0] == "text"
