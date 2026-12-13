# -*- coding: utf-8 -*-
import re
from pathlib import Path

from nvict_pass.core import sites
from nvict_pass.core.sites import host_of, same_site


def test_same_site():
    assert same_site("bank.nl", "bank.nl")
    assert same_site("bank.nl", "login.bank.nl") and same_site("login.bank.nl", "bank.nl")
    assert not same_site("evilbank.nl", "bank.nl") and not same_site("bank.nl.evil.com", "bank.nl")
    assert not same_site("nl", "bank.nl") and not same_site("", "bank.nl")


def test_shared_domains_only_match_exactly():
    assert same_site("mijn.github.io", "mijn.github.io")
    assert not same_site("mijn.github.io", "ander.github.io")
    assert not same_site("github.io", "ander.github.io") and not same_site("ander.github.io", "github.io")
    assert not same_site("co.uk", "winkel.co.uk")
    assert not same_site("synology.me", "nas.synology.me")
    assert not same_site("168.1.10", "192.168.1.10") and same_site("192.168.1.10", "192.168.1.10")


def test_host_of():
    assert host_of("https://WWW.Bank.nl:8443/x?y") == "bank.nl"
    assert host_of("bank.nl/login") == "bank.nl"
    assert host_of("https://gebruiker:pw@bank.nl") == "bank.nl"
    assert host_of("androidapp://nl.bank") == "" and host_of("") == ""


def test_same_lists_on_android():
    kotlin = (Path(__file__).parent.parent / "android/app/src/main/java/nl/nvict/pass/data/Sites.kt").read_text("utf-8")

    def block(name):
        body = kotlin.split(f"val {name} = setOf(")[1].split(")")[0]
        return set(re.findall(r'"([^"]+)"', body))

    assert block("SECOND_LEVEL") == set(sites.SECOND_LEVEL)
    assert block("SHARED") == set(sites.SHARED)
