-- Aman dijalankan ulang pada database yang sudah ada.
CREATE TABLE IF NOT EXISTS policy_chunks (
    id             integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document       text NOT NULL,
    title          text NOT NULL,
    section        text NOT NULL,
    content        text NOT NULL,
    effective_from date NOT NULL,
    effective_to   date,                 -- tanggal mulai tidak berlaku; kosong = masih berlaku
    embedding      vector(384) NOT NULL,
    search_text    tsvector NOT NULL GENERATED ALWAYS AS
                   (to_tsvector('indonesian', title || ' ' || section || ' ' || content)) STORED,
    UNIQUE (document, section),
    CHECK (effective_to > effective_from)
);
CREATE INDEX IF NOT EXISTS policy_chunks_search_idx ON policy_chunks USING gin (search_text);
GRANT SELECT ON policy_chunks TO handrail_app;
