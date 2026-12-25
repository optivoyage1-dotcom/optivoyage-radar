# Historique indépendant des prix OptiVoyage
- Archive publique : price_history.json. Elle ne contient que des relevés de prix publics et leurs sources; aucune donnée de voyageur.
- Nouveau lot : price_observations.json, schéma version 1. Ajouter seulement les prix effectivement lus, en conservant leur jour réel de consultation, devise, unité, dates, chambre, durée et taxes. Ne pas inventer une occupation, un vol, un prix ou la disponibilité.
- Le collecteur price_history.py valide, déduplique et ajoute les relevés à l'archive sans les redater. Il ne fait aucun appel réseau et ne crée aucun nouveau prix.
- Le workflow du radar public normal lance ce script cinq fois par jour; OptiVoyage synchronise l'archive lors de l'ouverture et toutes les 10 minutes pendant l'utilisation.
- Un futur adaptateur fournisseur ne doit être activé qu'après vérification des conditions d'accès et de réutilisation, et confirmation écrite d'un coût maximal de 0 $, sans carte, minimum d'achats ni dépassement facturable.
- Softvoyage : https://www.softvoyage.com/contact — demander accès consultation/API/export avec redirection vers l'agence partenaire, droits d'archivage, quotas bloquants, et couverture exacte des voyagistes.
- Redtag : https://www.redtag.ca/fr/social/affiliate/ — demander si les affiliés comparateurs peuvent recevoir les prix par catégorie et liens suivis, sans frais et avec autorisation écrite d'archiver les observations.
- Aucun partenaire ni accès d'inventaire accepté à ce stade. Les données de production ne sont pas simulées.
