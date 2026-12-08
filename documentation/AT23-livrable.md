# Livrable AT23 (v2) : assistant d'exploitation (LLM et règles) ancré dans l'état réel du réseau

> Version 2 du 08/12/2026, qui remplace la v1 (archivée dans `AT23-livrable-v1.md`). L'audit de cohérence (constat C4) a relevé deux défauts de la v1 :
> - elle n'était pas alimentée par les données de la plateforme : les métriques étaient saisies à la main ;
> - son moteur de règles de secours donnait des réponses **fausses** : « 3 slices », PLMN 001/01 dans les configurations générées (la plateforme est en 999/70), latence de « 2–5 ms » et débit de « ~500 Mbps » qui ne venaient d'aucune mesure.

## 1. Objectif

L'objectif est de fournir un assistant qui :

1. construit un **contexte factuel** à partir de l'état réel ;
2. diagnostique chaque slice par rapport au SLA du catalogue ;
3. propose une réallocation **vérifiée automatiquement** par rapport au catalogue ;
4. répond aux questions d'exploitation.

On mesure ensuite la justesse des réponses du LLM, avec et sans contexte.

## 2. Architecture (`at23v2/at23v2.py`, VM 6g)

| Fonction | Sources | Sortie |
|---|---|---|
| `contexte()` | `/etc/6g/slices.yaml` ; PLMN lu dans `/etc/open5gs/amf.yaml` (copie de vmcp) ; jumeau `/api/state` ; agents RAN `/state` et UPF `/cell` | Dictionnaire horodaté : 8 slices (SST/SD, 5QI, priorité, SLA, allocation, p95, perte, offert, servi, sessions), gNB, interfaces UE, mode de la cellule |
| `analyser()` | contexte | Sévérité par slice : `CRITIQUE` si slice de priorité ≤ 3 en défaut, `ALERTE`, `OK` |
| `proposer()` | contexte | Plan en Mbit/s (même règle que la xApp de l'AT13 v2), puis `verifier_plan()` : slices connues, somme ≤ capacité, plancher 0,5 × `rate_mbps` |
| `repondre_llm()` | Ollama TinyLlama (1,1 milliard de paramètres, CPU), température 0, graine 1 | Réponse en une ligne ; contexte JSON injecté dans le prompt |
| `evaluer()` | 8 questions dont la vérité est **calculée** sur le contexte | Scores : règles v1, règles v2, LLM sans contexte, LLM avec contexte |

## 3. Procédure

```bash
cd ~/6G/at23v2
python3 at23v2.py analyser            # diagnostic sur l'état courant
python3 at23v2.py proposer            # plan + vérification
python3 at23v2.py evaluer captures/eval_r1 amf_vmcp.yaml
```

## 4. Résultats mesurés (`captures/eval_r1`, `eval_r2`)

Les questions portent sur : le nombre de slices, le PLMN, le SLA d'URLLC, la slice la plus prioritaire, le SST de V2X, le nombre d'interfaces UE actives, les slices en violation et la capacité de la cellule.

| Répondeur | Score automatique r1 | Score automatique r2 | Après relecture (r1 / r2) | Durée par réponse |
|---|---|---|---|---|
| Règles v1 (textes figés) | 1/8 | 1/8 | **0/8 / 0/8** | < 1 ms |
| **Règles v2 (calculées sur le contexte)** | **8/8** | **8/8** | **8/8 / 8/8** | < 1 ms |
| TinyLlama sans contexte | 0/8 | 0/8 | 0/8 / 0/8 | 2 à 20 s |
| TinyLlama avec contexte | 3/8 | 2/8 | **2/8 / 2/8** | 2,1 à 20,5 s |

**Relecture manuelle.** Le contrôle automatique cherche la valeur attendue dans le texte de la réponse. Deux correspondances étaient fortuites :

- la réponse v1 « 3 slices : SST=1 (eMBB…), SST=2 (URLLC…) » a été comptée juste pour « slice la plus prioritaire = URLLC » ;
- TinyLlama avec contexte (r1) a défini le SST comme un « Starting System Time… défini à 4 secondes », ce qui a été compté juste pour « SST de V2X = 4 ».

Les deux réponses correctes de TinyLlama avec contexte sont le PLMN « 999/70 » et le SLA d'URLLC « 5 ».

**Proposition de réallocation.** Le plan est conforme dans les 2 exécutions : 8 slices, somme ≤ 100 Mbit/s, planchers respectés.

## 5. Analyse

- **Mesuré.** Le passage d'un texte figé à des réponses calculées sur l'état réel corrige toutes les erreurs de la v1 (0/8 → 8/8). C'est la correction principale de l'atelier.
- **Mesuré.** Un petit LLM local (TinyLlama, 1,1 milliard de paramètres, sur 2 vCPU) ne sait pas exploiter un contexte JSON de 8 slices. Il paraphrase la question, invente des définitions (« SST = Starting System Time ») et produit parfois une boucle répétitive. Le contexte améliore le score (0 → 2/8), mais pas assez pour un usage opérationnel.
- **Déduit.** Dans une architecture 6G « IA native », le LLM ne doit pas être la source de vérité. Il faut :
  - ancrer ses réponses sur des données mesurées (approche de type RAG ou outils) ;
  - vérifier automatiquement toute configuration qu'il propose, comme le fait `verifier_plan()` ;
  - garder un moteur déterministe pour les faits.

  Un modèle plus grand (7 à 8 milliards de paramètres) n'a pas été testé : il faudrait environ 8 Go de RAM et un GPU pour une latence acceptable, ce que la VM ne permet pas (7,6 Go de RAM au total, 2 vCPU).

## 6. Limites

- 8 questions seulement ; le contrôle automatique par correspondance de motif doit être complété par une relecture, comme ici.
- Une seule famille de modèles (TinyLlama) ; aucune comparaison avec un LLM plus grand.
- La proposition de réallocation n'est pas appliquée par l'assistant : elle est seulement vérifiée. L'application relève de la xApp de l'AT13 v2.

## 7. Incidents

| Incident | Cause | Parade |
|---|---|---|
| v1 : réponses fausses (3 slices, PLMN 001/01, chiffres non mesurés) | Textes écrits avant l'AT6-bis et jamais reliés aux données | v2 : réponses calculées sur le contexte réel ; PLMN lu dans la configuration AMF |
| Première évaluation interrompue (« No such file or directory ») | Redirection du journal vers `captures/` avant la création du dossier | `mkdir -p captures` puis relance (1 échec) |
| Deux faux positifs du score automatique | Correspondance de motif trop permissive | Relecture manuelle documentée ci-dessus |

## 8. Preuves

`at23v2/captures/eval_r{1,2}/evaluation.json`, `contexte.json`, `eval_r{1,2}.log` ; code `at23v2/at23v2.py`.
