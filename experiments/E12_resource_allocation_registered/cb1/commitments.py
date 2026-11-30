"""AM-0054 seal commitments (sha256 of each held-out set's salt). Kept in its own module so that the SEARCH stage's
preflight can verify that the sets are sealed WITHOUT importing cb1.sealed4 (QA-GPT finding 15). Filled by
`acra.py seal` before the PREREG freeze; None = not sealed (registered mode refuses)."""
COMMITMENTS = {"FINAL": "2f7ea8576de4e06dcd6cabf534c61652397031373b14db92d5db1b06ea832389", "ABL": "9b265f0222b9b845a86408ba852bd1dcf8cf7c21b569fd7cbe06a17590a020c0", "SHIFTED": "c8032dde94e85039367ee614570607a37bcd7239631c8fd7b1a9ca69015ab001"}
