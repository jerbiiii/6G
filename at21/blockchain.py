#!/usr/bin/env python3
"""
AT21 - Blockchain légère pour sécurité réseau 6G
Hash-chain SHA-256 + signatures HMAC
"""
import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timezone
from threading import Lock

BLOCKCHAIN_FILE = "/home/ubuntu/at21/data/blockchain.json"
SECRET_KEY = b"6G-AT21-secret-key-2024"


class Block:
    def __init__(self, index, timestamp, data, previous_hash):
        self.index = index
        self.timestamp = timestamp
        self.data = data
        self.previous_hash = previous_hash
        self.hash = self._compute_hash()
        self.hmac_sig = self._compute_hmac()

    def _compute_hash(self):
        content = json.dumps({
            "index": self.index,
            "timestamp": self.timestamp,
            "data": self.data,
            "previous_hash": self.previous_hash
        }, sort_keys=True)
        return hashlib.sha256(content.encode()).hexdigest()

    def _compute_hmac(self):
        return hmac.new(SECRET_KEY, self.hash.encode(), hashlib.sha256).hexdigest()

    def to_dict(self):
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "data": self.data,
            "previous_hash": self.previous_hash,
            "hash": self.hash,
            "hmac_sig": self.hmac_sig
        }

    @staticmethod
    def from_dict(d):
        b = Block.__new__(Block)
        b.index = d["index"]
        b.timestamp = d["timestamp"]
        b.data = d["data"]
        b.previous_hash = d["previous_hash"]
        b.hash = d["hash"]
        b.hmac_sig = d.get("hmac_sig", "")
        return b


class Blockchain:
    def __init__(self):
        self._lock = Lock()
        self.chain = []
        self._load()
        if not self.chain:
            self._create_genesis()

    def _create_genesis(self):
        genesis = Block(
            index=0,
            timestamp=datetime.now(timezone.utc).isoformat(),
            data={"type": "GENESIS", "message": "AT21 6G Blockchain initialisée"},
            previous_hash="0" * 64
        )
        self.chain.append(genesis)
        self._save()

    def add_block(self, data):
        with self._lock:
            last = self.chain[-1]
            block = Block(
                index=last.index + 1,
                timestamp=datetime.now(timezone.utc).isoformat(),
                data=data,
                previous_hash=last.hash
            )
            self.chain.append(block)
            self._save()
            return block

    def validate_chain(self):
        errors = []
        for i in range(1, len(self.chain)):
            current = self.chain[i]
            previous = self.chain[i - 1]

            # Vérification hash précédent
            if current.previous_hash != previous.hash:
                errors.append(f"Bloc {i}: previous_hash invalide (tamper détecté)")

            # Vérification hash propre
            recomputed = Block(
                index=current.index,
                timestamp=current.timestamp,
                data=current.data,
                previous_hash=current.previous_hash
            )
            if recomputed.hash != current.hash:
                errors.append(f"Bloc {i}: hash altéré (tamper détecté)")

            # Vérification HMAC
            expected_hmac = hmac.new(SECRET_KEY, current.hash.encode(), hashlib.sha256).hexdigest()
            if current.hmac_sig != expected_hmac:
                errors.append(f"Bloc {i}: signature HMAC invalide")

        return {
            "valid": len(errors) == 0,
            "total_blocks": len(self.chain),
            "errors": errors,
            "checked_at": datetime.now(timezone.utc).isoformat()
        }

    def get_chain(self):
        return [b.to_dict() for b in self.chain]

    def _save(self):
        os.makedirs(os.path.dirname(BLOCKCHAIN_FILE), exist_ok=True)
        with open(BLOCKCHAIN_FILE, "w") as f:
            json.dump([b.to_dict() for b in self.chain], f, indent=2)

    def _load(self):
        if os.path.exists(BLOCKCHAIN_FILE):
            try:
                with open(BLOCKCHAIN_FILE) as f:
                    data = json.load(f)
                self.chain = [Block.from_dict(d) for d in data]
            except Exception:
                self.chain = []
