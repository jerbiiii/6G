# Archives v1 (copiées le 05/12/2026 depuis ~/atXX de la VM 6g, pour traçabilité)

**Ces scripts ne produisent pas de mesures valides.** L'audit du 03/12/2026 (`documentation/AUDIT_PROJET_2026-12-03.md`, §2) a montré ce qui suit :
- AT15 : résultats écrits en dur ;
- AT16 : sockets sur 127.0.0.1, ligne V2V calculée ;
- AT17 : netem sur `lo` ;
- AT18 : gain « −77 % » écrit en dur ;
- AT19 : chiffres tirés au hasard (`random.uniform`), et livrable généré par `gen_livrable.sh` et `fix*.py` ;
- AT26 : latence calculée par une formule, `tc` sur une interface `dummy`.

Ils sont remplacés par les versions mesurées : `at15v2/`, `at16v2/`, `at17v2/`, `at18v2/`, `at19v2/`, `at26v2/` (sections « 0. Version 2 » des livrables). Ne pas les citer comme preuves.

`avancement_doublon_ancien.md` est l'ancien doublon `documentation/avancement (2).md` (audit §3, point 7). La version à jour est `documentation/avancement.md`.
