# Paired witnesses for effect attribution

Run `python3 verify_witnesses.py` from this directory. The check requires the Python standard library.

- `sqlite_writer_pair.json` preserves the retained request-ordered replies and business snapshots for two observed serial retry orders. The per-transaction readbacks and receipts identify different writing attempts, A and B.
- `git_grant_pair.json` preserves the reduced audit views from two recorded native Git histories with the dispatch binding withheld. Each view identifies A as the writer. The separately recorded dispatch and issuance evidence identifies g2 and g4 respectively. Three synthetic Git object IDs have consistent one-to-one aliases.

Each JSON file identifies the frozen author-side source by logical identifier, SHA-256, and record pointers for both histories. The verifier compares the shareable canonical views byte for byte and checks the relevant facts from the supplied records. Its checks use the archived views and recorded truth. Native execution and capture are separate procedures.
