-- Index Book finding aid and typed/handwritten page classes.
--
-- The handwritten grantor/grantee Index Books (Martin: 1883-1992) are not
-- transcribed. Each page is tagged with the letter group its surnames share,
-- so a search for "Wilson" opens the right stretch of pages in the right book.
-- Record volumes (Deed Records, OGL, ...) get a typed / form / handwritten
-- class from OCR confidence on sampled pages, which says where machine text is
-- usable and where only a person (or a handwriting model) can read the page.
--
-- Idempotent; the clerk load runs it before staging.

CREATE TABLE IF NOT EXISTS idx_book (
    county_fips  char(5) NOT NULL REFERENCES county(fips) ON DELETE CASCADE,
    book         text    NOT NULL,            -- '1', '2&3', '10', '1A'
    views        text    NOT NULL,            -- 'D', 'R' or 'DR' (both bound together)
    year_from    integer,
    year_to      integer,
    rel_path     text    NOT NULL,            -- the book's PDF inside the delivery
    pages        integer,
    separate_firms boolean NOT NULL DEFAULT false,  -- companies indexed on their own pages
    PRIMARY KEY (county_fips, rel_path)
);
ALTER TABLE idx_book ADD COLUMN IF NOT EXISTS separate_firms boolean NOT NULL DEFAULT false;

CREATE TABLE IF NOT EXISTS idx_page (
    county_fips  char(5) NOT NULL,
    rel_path     text    NOT NULL,
    pdf_page     integer NOT NULL,
    kind         text    NOT NULL,            -- index, empty, key, cover, other
    view         char(1),                     -- D (grantor/direct) or R (grantee/reverse)
    printed_page text,
    prefix       text[],                      -- letter groups on the page, e.g. {Pa} or {Pa,Pe}
    first_name   text,                        -- first/last legible surname (approximate)
    last_name    text,
    corp         boolean NOT NULL DEFAULT false,
    inferred     boolean NOT NULL DEFAULT false,  -- not read; filled from the pages either side
    method       text,                        -- how the page was tagged: visual, htr, manual
    note         text,
    PRIMARY KEY (county_fips, rel_path, pdf_page),
    FOREIGN KEY (county_fips, rel_path) REFERENCES idx_book (county_fips, rel_path) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_page_prefix ON idx_page USING gin (prefix);

-- One row per sampled page of a record volume.
CREATE TABLE IF NOT EXISTS clerk_page_sample (
    county_fips  char(5) NOT NULL,
    series       text    NOT NULL,
    volume       text    NOT NULL,
    rel_path     text    NOT NULL,
    pdf_page     integer NOT NULL,
    ink          real,                        -- share of dark pixels
    words        integer,                     -- OCR tokens
    good_words   integer,                     -- confident, dictionary-shaped tokens
    mean_conf    real,
    page_class   text,                        -- typed, form, handwritten, blank
    PRIMARY KEY (county_fips, rel_path, pdf_page)
);

CREATE TABLE IF NOT EXISTS stage_idx_book (LIKE idx_book);
ALTER TABLE stage_idx_book ADD COLUMN IF NOT EXISTS separate_firms boolean NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS stage_idx_page (LIKE idx_page);
CREATE TABLE IF NOT EXISTS stage_page_sample (LIKE clerk_page_sample);

-- Per volume: how many sampled pages fall in each class, and the call.
CREATE OR REPLACE VIEW v_volume_text AS
SELECT county_fips, series, volume, min(rel_path) AS rel_path,
       count(*) AS sampled,
       count(*) FILTER (WHERE page_class = 'typed')       AS typed,
       count(*) FILTER (WHERE page_class = 'form')        AS form,
       count(*) FILTER (WHERE page_class = 'handwritten') AS handwritten,
       count(*) FILTER (WHERE page_class = 'blank')       AS blank,
       CASE
         WHEN count(*) FILTER (WHERE page_class = 'typed') * 2 > count(*) FILTER (WHERE page_class <> 'blank')
           THEN 'typed'
         WHEN count(*) FILTER (WHERE page_class = 'handwritten') * 2 > count(*) FILTER (WHERE page_class <> 'blank')
           THEN 'handwritten'
         WHEN count(*) FILTER (WHERE page_class <> 'blank') = 0 THEN 'blank'
         ELSE 'mixed'
       END AS volume_class
FROM clerk_page_sample
GROUP BY county_fips, series, volume;

-- Contiguous runs of pages with the same view and letter group: the table of
-- contents a person would write on the cover of each book.
CREATE OR REPLACE VIEW v_idx_sections AS
WITH p AS (
    SELECT ip.*, b.book, b.year_from, b.year_to,
           array_to_string(ip.prefix, '|') AS grp
    FROM idx_page ip JOIN idx_book b USING (county_fips, rel_path)
    WHERE ip.kind = 'index' AND ip.prefix IS NOT NULL
), g AS (
    -- a run continues while the next page of the same view and group is at most
    -- two pages on (books with both views alternate D and R page by page)
    SELECT p.*, CASE WHEN pdf_page - lag(pdf_page) OVER w <= 2 THEN 0 ELSE 1 END AS brk
    FROM p WINDOW w AS (PARTITION BY county_fips, rel_path, view, grp ORDER BY pdf_page)
), r AS (
    SELECT g.*, sum(brk) OVER (PARTITION BY county_fips, rel_path, view, grp ORDER BY pdf_page) AS run
    FROM g
)
SELECT county_fips, book, rel_path, view, grp AS letter_group, year_from, year_to,
       min(pdf_page) AS first_page, max(pdf_page) AS last_page, count(*) AS pages
FROM r GROUP BY county_fips, book, rel_path, view, grp, year_from, year_to, run;
