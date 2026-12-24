import pytest

from database import contacts


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):

    monkeypatch.setattr(
        contacts,
        "DB_PATH",
        tmp_path / "test.db"
    )

    contacts.initialize()


def test_normalize_number():
    assert contacts.normalize_number(
        "+91 9000000000"
    ) == "919000000000@s.whatsapp.net"


def test_invalid_number():
    with pytest.raises(ValueError):
        contacts.normalize_number("invalid")


def test_pending_contact():

    jid = "919000000000@s.whatsapp.net"

    contacts.create_request("123", jid)

    assert contacts.get_contact(jid) is None


def test_valid_consent():

    jid = "919000000000@s.whatsapp.net"

    code = contacts.create_request("123", jid)

    assert contacts.approve(jid, code)

    assert contacts.get_contact(jid) is not None


def test_invalid_consent():

    jid = "919000000000@s.whatsapp.net"

    contacts.create_request("123", jid)

    assert not contacts.approve(jid, "incorrect")


def test_conversation_selection():

    jid = "919000000000@s.whatsapp.net"

    code = contacts.create_request("123", jid)
    contacts.approve(jid, code)

    row = contacts.get_contact(jid)

    assert contacts.select_contact("123", row["id"])

    assert contacts.active_contact("123") is not None


def test_cross_user_isolation():

    jid = "919000000000@s.whatsapp.net"

    code = contacts.create_request("123", jid)
    contacts.approve(jid, code)

    row = contacts.get_contact(jid)

    assert not contacts.select_contact("456", row["id"])


def test_revoke_consent():

    jid = "919000000000@s.whatsapp.net"

    code = contacts.create_request("123", jid)
    contacts.approve(jid, code)

    row = contacts.get_contact(jid)

    contacts.select_contact("123", row["id"])
    contacts.revoke("123", row["id"])

    assert contacts.get_contact(jid) is None
    assert contacts.active_contact("123") is None


def test_code_cannot_be_reused():

    jid = "919000000000@s.whatsapp.net"

    code = contacts.create_request("123", jid)

    assert contacts.approve(jid, code)
    assert not contacts.approve(jid, code)
