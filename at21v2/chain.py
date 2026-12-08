#!/usr/bin/env python3
"""AT21 v2 : registre infalsifiable (chaine de blocs privee, a permission) pour les evenements de la plateforme 6G.
Chaque bloc : index, horodatage, participant (domaine emetteur), type d'evenement, donnees, hash du bloc precedent,
hash SHA-256 du contenu, signature HMAC-SHA256 avec la cle DU PARTICIPANT.
Difference avec la v1 : la v1 signait tout avec une cle unique ecrite en dur dans le code du depot (donc falsifiable par
quiconque lit le depot). Ici, une cle par participant, generee a la premiere utilisation dans un dossier hors depot (droits 600).
Limite assumee : un seul processus (le collecteur) detient les cles de tous les domaines ; pas de consensus distribue."""
import hashlib, hmac, json, os, secrets, threading, time

PARTICIPANTS = ("ran", "upf", "near-rt-ric", "jumeau", "capteur-securite")

class Chain:
    def __init__(self, path, key_dir):
        self.path, self.key_dir, self.lock = path, key_dir, threading.Lock()
        os.makedirs(os.path.dirname(path), exist_ok=True); os.makedirs(key_dir, mode=0o700, exist_ok=True)
        self.keys = {p: self._key(p) for p in PARTICIPANTS}
        self.blocks = json.load(open(path)) if os.path.exists(path) else []
        if not self.blocks:
            self._append("jumeau", "GENESE", {"message": "registre AT21 v2", "participants": list(PARTICIPANTS)})

    def _key(self, p):
        f = os.path.join(self.key_dir, f"{p}.key")
        if not os.path.exists(f):
            fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600); os.write(fd, secrets.token_hex(32).encode()); os.close(fd)
        return open(f, "rb").read().strip()

    @staticmethod
    def digest(b):
        c = {k: b[k] for k in ("index", "ts", "participant", "type", "data", "prev")}
        return hashlib.sha256(json.dumps(c, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def _append(self, participant, typ, data):
        b = {"index": len(self.blocks), "ts": round(time.time(), 3), "participant": participant, "type": typ, "data": data,
             "prev": self.blocks[-1]["hash"] if self.blocks else "0" * 64}
        b["hash"] = self.digest(b)
        b["sig"] = hmac.new(self.keys[participant], b["hash"].encode(), hashlib.sha256).hexdigest()
        self.blocks.append(b)
        return b

    def add(self, participant, typ, data):
        with self.lock:
            b = self._append(participant, typ, data)
            tmp = self.path + ".tmp"; json.dump(self.blocks, open(tmp, "w"), ensure_ascii=False); os.replace(tmp, self.path)
            return b

    def validate(self, blocks=None):
        blocks = self.blocks if blocks is None else blocks; err = []
        for i, b in enumerate(blocks):
            if b["index"] != i: err.append(f"bloc {i} : index {b['index']} (insertion ou suppression)")
            if b["prev"] != (blocks[i - 1]["hash"] if i else "0" * 64): err.append(f"bloc {i} : chainage rompu (prev)")
            if self.digest(b) != b["hash"]: err.append(f"bloc {i} : contenu modifie (hash)")
            k = self.keys.get(b["participant"])
            if not k or not hmac.compare_digest(hmac.new(k, b["hash"].encode(), hashlib.sha256).hexdigest(), b["sig"]):
                err.append(f"bloc {i} : signature invalide pour le participant {b['participant']}")
        return {"valide": not err, "blocs": len(blocks), "erreurs": err}
