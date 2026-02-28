"""Simple test to verify `list_customers` behavior with an empty DB.
Run: python scripts/test_customers_empty_db.py
"""
import json
from datetime import datetime
import sys
import os

# ensure project root is on sys.path so imports work when run as a script
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

class FakeQuery:
    def __init__(self, results):
        self._results = results
    def offset(self, n):
        return self
    def limit(self, n):
        return self
    def filter(self, *args, **kwargs):
        return self
    def all(self):
        return self._results

class FakeDB:
    def __init__(self, customers=None, txs=None):
        self._customers = customers or []
        self._txs = txs or []
    def query(self, model):
        name = getattr(model, '__name__', str(model))
        if name == 'Customer':
            return FakeQuery(self._customers)
        if name == 'SalesTransaction':
            return FakeQuery(self._txs)
        return FakeQuery([])

if __name__ == '__main__':
    from routes.customers import list_customers

    fake_db = FakeDB(customers=[], txs=[])
    result = list_customers(limit=10, offset=0, db=fake_db)
    print(json.dumps(result, default=str, indent=2))
