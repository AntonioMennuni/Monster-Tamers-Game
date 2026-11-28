"""Oggetti piccoli in memoria per sostituire dipendenze di una sola funzione.

Non eseguono SQL e non espongono HTTP. Il test decide quali righe o risposte
restituire e controlla commit, rollback, chiusure e chiamate effettuate.
"""
import copy
from collections import deque


class Cursor:
    """Cursore controllato: registra le query e restituisce righe gia preparate."""
    def __init__(self, rows=(), error=None, rowcount=1):
        self.rows = deque(rows)
        self.error, self.rowcount = error, rowcount
        self.queries = []
        self.closed = False

    def execute(self, query, params=None):
        self.queries.append((query, params))
        if self.error:
            raise self.error

    def fetchone(self):
        return self.rows.popleft() if self.rows else None

    def fetchall(self):
        rows = list(self.rows)
        self.rows.clear()
        return rows

    def close(self):
        self.closed = True


class Connection:
    """Connessione controllata: distingue successo, annullamento e rilascio delle risorse."""
    def __init__(self, cursor):
        self.test_cursor = cursor
        self.commits = self.rollbacks = 0
        self.closed = False

    def cursor(self, **kwargs):
        return self.test_cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


class HttpResponse:
    """Risposta Requests in memoria; payload puo anche essere un'eccezione JSON."""
    def __init__(self, payload=None, status=200, content=b"response", headers=None):
        self.payload, self.status_code, self.content = payload, status, content
        self.headers = headers or {}
        self.ok = status < 400

    def json(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return copy.deepcopy(self.payload)
