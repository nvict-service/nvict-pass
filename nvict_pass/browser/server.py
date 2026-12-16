# -*- coding: utf-8 -*-
"""De kant van de browserkoppeling in het NVict Pass-venster.

NVict_Pass_Browser.exe (gestart door de browser) stuurt elk ontsleuteld verzoek via een lokale
verbinding (named pipe, alleen voor deze Windows-gebruiker) hierheen. Een browser moet eerst
gekoppeld zijn ("associate"); dat vraagt altijd een bevestiging in NVict Pass. Daarna gaan alleen
de inloggegevens mee die bij de website horen.
"""
from __future__ import annotations

import hashlib
import json
import struct
import uuid as uuidlib
from urllib.parse import urlsplit

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from ..core import generator, passkeys
from ..core.sites import host_of, same_site
from . import protocol
from .protocol import BackendError


def database_hash(root_uuid: str) -> str:
    """Zoals KeePassXC: SHA-256 van de UUID van de hoofdgroep."""
    return hashlib.sha256(uuidlib.UUID(root_uuid).bytes).hexdigest()


class _Connection:
    def __init__(self, socket: QLocalSocket):
        self.socket = socket
        self.buffer = b""


class BrowserServer(QObject):
    """Luistert naar NVict_Pass_Browser.exe en geeft verzoeken aan `handler(action, data, client_key,
    trigger_unlock, reply)`; `reply` wordt aangeroepen met ("ok", dict) of ("error", code, tekst)."""

    def __init__(self, handler, parent=None):
        super().__init__(parent)
        self._handler = handler
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._accept)
        self._connections: list[_Connection] = []

    def start(self) -> bool:
        if self._server.isListening():
            return True
        name = protocol.pipe_name()
        QLocalServer.removeServer(name)
        return self._server.listen(name)

    def stop(self) -> None:
        self._server.close()
        for c in list(self._connections):
            c.socket.abort()
        self._connections.clear()

    @property
    def listening(self) -> bool:
        return self._server.isListening()

    def _accept(self):
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            conn = _Connection(socket)
            self._connections.append(conn)
            socket.readyRead.connect(lambda c=conn: self._read(c))
            socket.disconnected.connect(lambda c=conn: self._drop(c))

    def _drop(self, conn: _Connection):
        if conn in self._connections:
            self._connections.remove(conn)
        conn.socket.deleteLater()

    def _read(self, conn: _Connection):
        conn.buffer += bytes(conn.socket.readAll())
        while len(conn.buffer) >= 4:
            (length,) = struct.unpack("<I", conn.buffer[:4])
            if len(conn.buffer) < 4 + length:
                return
            body, conn.buffer = conn.buffer[4:4 + length], conn.buffer[4 + length:]
            try:
                request = json.loads(body.decode("utf-8"))
            except ValueError:
                self._send(conn, {"ok": False, "code": protocol.ERR_EMPTY_MESSAGE, "error": "Bad request"})
                continue
            self._dispatch(conn, request)

    def _dispatch(self, conn: _Connection, request: dict):
        answered = []

        def reply(kind, *args):
            if answered:
                return
            answered.append(True)
            if kind == "ok":
                self._send(conn, {"ok": True, "data": args[0]})
            else:
                self._send(conn, {"ok": False, "code": args[0], "error": args[1]})

        try:
            self._handler(str(request.get("action", "")), request.get("data") or {}, str(request.get("client_key", "")),
                          bool(request.get("trigger_unlock")), reply)
        except BackendError as exc:
            reply("error", exc.code, str(exc))
        except Exception as exc:  # het venster mag hier nooit door vastlopen
            reply("error", protocol.ERR_UNKNOWN, str(exc))

    def _send(self, conn: _Connection, payload: dict):
        if conn not in self._connections:
            return
        data = json.dumps(payload).encode("utf-8")
        conn.socket.write(struct.pack("<I", len(data)) + data)
        conn.socket.flush()


class BrowserBridge(QObject):
    """Wat de extensie mag vragen. Het venster kan meerdere databases open hebben (tabbladen): de koppeling en de hash
    gaan over de database in beeld (zoals KeePassXC); inloggegevens en passkeys komen uit alle ontgrendelde databases
    waarmee deze browser gekoppeld is."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.server = BrowserServer(self.handle, self)

    # --- hulp ----------------------------------------------------------------

    def _vault(self, trigger_unlock: bool = False):
        vault = self.window.browser_vault()
        if vault is None or vault.locked:
            if trigger_unlock:
                self.window.bring_to_front()
            raise BackendError(protocol.ERR_DATABASE_NOT_OPENED, "Database not opened")
        return vault

    def _matching(self, data: dict, trigger_unlock: bool = False) -> list:
        """Alle ontgrendelde databases waarmee deze browser gekoppeld is; de database in beeld eerst."""
        first = self._vault(trigger_unlock)
        vaults = [first] + [v for v in self.window.unlocked_vaults() if v is not first]
        found = []
        for vault in vaults:
            try:
                self._check_keys(vault, data)
            except BackendError:
                continue
            found.append(vault)
        if not found:
            raise BackendError(protocol.ERR_ASSOCIATION_FAILED, "Association failed")
        return found

    def _hash(self, vault) -> str:
        return database_hash(vault.root_uuid)

    def _keys(self, vault) -> dict:
        """Koppelingen uit de database. Een koppeling die nog in het instellingenbestand stond (eerdere versie)
        verhuist eerst naar de database: daar is hij versleuteld."""
        settings = self.window.settings
        old = settings.browser_keys.get(self._hash(vault))
        if old:
            known = vault.browser_keys()
            for name, key in old.items():
                if name not in known:
                    vault.set_browser_key(name, key)
            settings.browser_keys = {h: k for h, k in settings.browser_keys.items() if h != self._hash(vault)}
            settings.save()
        return vault.browser_keys()

    def _check_keys(self, vault, data: dict) -> None:
        """Minstens één van de meegestuurde koppelingen moet bij deze database horen."""
        known = self._keys(vault)
        pairs = data.get("keys") or [{"id": data.get("id"), "key": data.get("key")}]
        for pair in pairs:
            if isinstance(pair, dict) and pair.get("id") in known and known[pair["id"]] == pair.get("key"):
                return
        raise BackendError(protocol.ERR_ASSOCIATION_FAILED, "Association failed")

    # --- verzoeken -----------------------------------------------------------

    def handle(self, action, data, client_key, trigger_unlock, reply):
        if action == "get-databasehash":
            vault = self._vault(trigger_unlock)
            reply("ok", {"hash": self._hash(vault)})
        elif action == "associate":
            self._associate(data, client_key, reply)
        elif action == "test-associate":
            vault = self._vault(trigger_unlock)
            self._check_keys(vault, data)
            reply("ok", {"hash": self._hash(vault), "id": data.get("id")})
        elif action == "get-logins":
            self._logins(self._matching(data, trigger_unlock), data, reply)
        elif action == "set-login":
            vaults = []
            for v in [self._vault(trigger_unlock)] + self.window.unlocked_vaults():
                if v in vaults:
                    continue
                try:
                    self._check_keys(v, {"keys": data.get("keys"), "id": data.get("id"),
                                         "key": self._keys(v).get(data.get("id"))})
                except BackendError:
                    continue
                vaults.append(v)
            if not vaults:
                raise BackendError(protocol.ERR_ASSOCIATION_FAILED, "Association failed")
            self._set_login(vaults, data, reply)
        elif action == "generate-password":
            reply("ok", {"password": generator.generate()})
        elif action == "get-database-groups":
            vault = self._vault(trigger_unlock)
            reply("ok", {"groups": {"groups": [self._group_tree(vault)]}, "defaultGroup": "",
                         "defaultGroupAlwaysAllow": False})
        elif action == "create-new-group":
            vault = self._vault(trigger_unlock)
            self._create_group(vault, str(data.get("groupName") or ""), reply)
        elif action == "lock-database":
            self.window.lock()
            raise BackendError(protocol.ERR_DATABASE_NOT_OPENED, "Database not opened")
        elif action == "get-totp":
            reply("ok", {"totp": ""})
        elif action == "passkeys-register":
            self._passkey_register(self._matching(data, trigger_unlock)[0], data, reply)
        elif action == "passkeys-get":
            self._passkey_get(self._matching(data, trigger_unlock), data, reply)
        else:
            raise BackendError(protocol.ERR_INCORRECT_ACTION, "Action not supported by NVict Pass")

    def _associate(self, data, client_key, reply):
        vault = self._vault(trigger_unlock=True)
        if not data.get("key") or data.get("key") != client_key or not data.get("idKey"):
            raise BackendError(protocol.ERR_ASSOCIATION_FAILED, "Association failed")
        name = self.window.ask_browser_association(vault.name)
        if not name:
            raise BackendError(protocol.ERR_ACTION_DENIED, "Action cancelled or denied")
        keys = self._keys(vault)
        base, n = name, 2
        while name in keys:  # zelfde naam al in gebruik door een andere browser
            name = f"{base} {n}"
            n += 1
        self.window.run_for_browser(
            vault.set_browser_key, name, data["idKey"],
            on_done=lambda _r: reply("ok", {"hash": self._hash(vault), "id": name}),
            on_error=lambda exc: reply("error", protocol.ERR_UNKNOWN, str(exc)))

    def _session(self, vault) -> dict:
        """Wat voor deze geopende database al beantwoord is (tot vergrendelen): per site de items die één keer
        zijn toegestaan of geweigerd, zodat dezelfde vraag niet steeds terugkomt."""
        store = self.__dict__.setdefault("_sessions", {})
        for key in [k for k, (v, _s) in store.items() if v.locked]:
            del store[key]   # vergrendeld: de antwoorden vervallen
        if id(vault) not in store:
            store[id(vault)] = (vault, {"allowed": {}, "denied": {}})
        return store[id(vault)][1]

    def _logins(self, vaults: list, data, reply) -> None:
        """Inloggegevens voor een site uit alle gekoppelde, ontgrendelde databases. Een item gaat pas naar de browser
        nadat de gebruiker dat in NVict Pass voor die site heeft toegestaan: een gekaapte extensie kan zo niets
        ongezien opvragen."""
        site = host_of(str(data.get("url") or ""))
        if not site:
            raise BackendError(protocol.ERR_NO_URL, "No URL provided")
        matches = []   # (database, item)
        for vault in vaults:
            for e in vault.entries():
                urls = [e.url] + [f.value for f in e.fields if f.name.upper().startswith(("URL", "KP2A_URL"))]
                if any(same_site(host_of(u), site) for u in urls if u and not u.startswith("androidapp://")):
                    matches.append((vault, e))
        if not matches:
            raise BackendError(protocol.ERR_NO_LOGINS, "No logins found")

        def once(vault):
            return self._session(vault)["allowed"].setdefault(site, set())

        def denied(vault):
            return self._session(vault)["denied"].setdefault(site, set())

        allowed = [(v, e) for v, e in matches if e.uuid in once(v) or site in v.browser_sites(e.uuid)]
        pending = [(v, e) for v, e in matches if (v, e) not in allowed and e.uuid not in denied(v)]
        show_db = len({id(v) for v, _e in matches}) > 1

        def answer(found_items):
            if not found_items:
                reply("error", protocol.ERR_NO_LOGINS, "No logins found")
                return
            found = [{
                "login": e.username, "name": e.title, "password": e.password, "uuid": _hex_uuid(e.uuid),
                "group": (f"{v.name} / " if show_db else "") + (e.group_path or ("" if show_db else v.name)),
                "totp": "", "expired": "false", "skipAutoSubmit": "false", "stringFields": [],
            } for v, e in found_items]
            reply("ok", {"count": str(len(found)), "entries": found, "hash": self._hash(vaults[0])})

        if not pending or self.__dict__.get("_asking"):
            # niets te vragen, of er staat al een vraag open: alleen wat al toegestaan is
            answer(allowed)
            return
        self._asking = True
        try:
            choice = self.window.ask_browser_access(
                site, [(e.uuid, (f"{e.title}  ({v.name})" if show_db else e.title), e.username) for v, e in pending])
        finally:
            self._asking = False
        chosen, remember = choice if choice else ([], False)
        for v, e in pending:
            (once(v) if e.uuid in chosen else denied(v)).add(e.uuid)
        result = allowed + [(v, e) for v, e in pending if e.uuid in chosen]
        answer(result)
        if chosen and remember:
            for vault in {id(v): v for v, e in pending if e.uuid in chosen}.values():
                uids = [e.uuid for v, e in pending if v is vault and e.uuid in chosen]
                self.window.run_for_browser(vault.allow_browser_site, uids, site,
                                            on_done=lambda _r: None, on_error=lambda _exc: None)

    def _set_login(self, vaults: list, data, reply):
        vault = vaults[0]
        login = str(data.get("login") or "")
        password = str(data.get("password") or "")
        url = str(data.get("submitUrl") or data.get("url") or "")
        site = host_of(url)
        existing = str(data.get("uuid") or "")
        group = _dashed_uuid(str(data.get("groupUuid") or "")) or None
        if group and not any(g.uuid == group for g in vault.groups()):
            group = None

        def done(_result):
            self.window.after_browser_save()
            reply("ok", {"count": None, "entries": None, "error": "success", "hash": self._hash(vault)})

        def failed(exc):
            reply("error", protocol.ERR_UNKNOWN, str(exc))

        if existing:
            uid = _dashed_uuid(existing)
            entry = None
            for candidate in vaults:   # het item kan in elke gekoppelde database staan
                try:
                    entry = candidate.get(uid)
                except Exception:
                    continue
                vault = candidate
                break
            if entry is None:
                raise BackendError(protocol.ERR_NO_VALID_UUID, "No valid UUID provided")
            # Een bestaand wachtwoord overschrijven gebeurt nooit zonder bevestiging in NVict Pass zelf
            if not self.window.ask_browser_update(entry.title, login or entry.username):
                raise BackendError(protocol.ERR_ACTION_DENIED, "Action cancelled or denied")
            self.window.run_for_browser(vault.update, uid, entry.title, login or entry.username, password, entry.url,
                                        entry.notes, entry.fields, None, on_done=done, on_error=failed)
        else:
            title = site.split(".")[-2].capitalize() if site.count(".") >= 1 else (site or "Website")
            full_url = url if "://" in url else (f"https://{site}" if site else "")
            # Alleen het adres zonder pad en parameters bewaren
            if full_url:
                parts = urlsplit(full_url)
                full_url = f"{parts.scheme}://{parts.netloc}"
            self.window.run_for_browser(vault.add, title, login, password, full_url, "", [], group,
                                        on_done=done, on_error=failed)

    # --- passkeys ------------------------------------------------------------

    @staticmethod
    def _passkey_error(reply, code: int):
        """Zoals KeePassXC: een gewoon antwoord met daarin de foutcode."""
        reply("ok", {"response": {"errorCode": code}})

    def _passkey_register(self, vault, data, reply):
        options = data.get("publicKey") or {}
        origin = str(data.get("origin") or "")
        try:
            rp_id = passkeys.check_rp_id((options.get("rp") or {}).get("id"), origin)
            stored = [p for p in vault.passkeys() if p.rp_id.lower() == rp_id]
            if passkeys.excluded(options, stored):
                self._passkey_error(reply, passkeys.ERR_EXCLUDED)
                return
            username = str((options.get("user") or {}).get("name") or "")
            candidates = [e for e in vault.entries()
                          if any(same_site(host_of(u), rp_id) or same_site(rp_id, host_of(u)) for u in [e.url] if u)]
            choice = self.window.ask_passkey_register(rp_id, username, candidates)
            if choice is None:
                self._passkey_error(reply, passkeys.ERR_CANCELED)
                return
            reg = passkeys.register(options, origin)
        except passkeys.PasskeyError as exc:
            self._passkey_error(reply, exc.code)
            return

        def done(_uid):
            self.window.after_browser_save()
            reply("ok", {"response": reg.response})

        self.window.run_for_browser(vault.add_passkey, reg, origin, choice or None, on_done=done,
                                    on_error=lambda exc: self._passkey_error(reply, passkeys.ERR_UNKNOWN))

    def _passkey_get(self, vaults: list, data, reply):
        options = data.get("publicKey") or {}
        origin = str(data.get("origin") or "")
        try:
            rp_id, found = passkeys.matching(options, origin, [p for v in vaults for p in v.passkeys()])
            if not found:
                self._passkey_error(reply, protocol.ERR_NO_LOGINS)
                return
            chosen = self.window.ask_passkey_login(rp_id, found)
            if chosen is None:
                self._passkey_error(reply, passkeys.ERR_CANCELED)
                return
            response = passkeys.assertion(options, origin, rp_id, chosen)
        except passkeys.PasskeyError as exc:
            self._passkey_error(reply, exc.code)
            return
        except ValueError:
            self._passkey_error(reply, passkeys.ERR_UNKNOWN)
            return
        self.window.settings.mark_used(chosen.entry_uuid)
        reply("ok", {"response": response})

    def _group_tree(self, vault) -> dict:
        groups = vault.groups()
        children: dict[str | None, list] = {}
        for g in groups:
            children.setdefault(g.parent, []).append(g)

        def node(g):
            return {"name": g.name or vault.name, "uuid": _hex_uuid(g.uuid),
                    "children": [node(c) for c in children.get(g.uuid, [])]}

        root = next(g for g in groups if g.parent is None)
        return node(root)

    def _create_group(self, vault, path: str, reply):
        names = [p.strip() for p in path.replace("\\", "/").split("/") if p.strip()]
        if not names:
            raise BackendError(protocol.ERR_CANNOT_CREATE_GROUP, "Cannot create new group")
        groups = vault.groups()
        parent = next(g.uuid for g in groups if g.parent is None)
        todo = list(names)
        while todo:
            match = next((g for g in groups if g.parent == parent and g.name == todo[0]), None)
            if match is None:
                break
            parent = match.uuid
            todo.pop(0)
        if not todo:
            reply("ok", {"name": names[-1], "uuid": _hex_uuid(parent)})
            return

        def make():
            current = parent
            for name in todo:
                current = vault.add_group(current, name)
            return current

        def done(uid):
            self.window.after_browser_save()
            reply("ok", {"name": names[-1], "uuid": _hex_uuid(uid)})

        self.window.run_for_browser(make, on_done=done,
                                    on_error=lambda exc: reply("error", protocol.ERR_CANNOT_CREATE_GROUP, str(exc)))


def _hex_uuid(value: str) -> str:
    """KeePassXC geeft UUID's als 32 hex-tekens zonder streepjes."""
    return value.replace("-", "").lower()


def _dashed_uuid(value: str) -> str:
    value = (value or "").strip().replace("-", "")
    if len(value) != 32:
        return ""
    try:
        return str(uuidlib.UUID(hex=value))
    except ValueError:
        return ""
