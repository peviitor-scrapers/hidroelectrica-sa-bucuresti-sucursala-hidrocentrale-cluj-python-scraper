# hidroelectrica-sa-bucuresti-sucursala-hidrocentrale-cluj-python-scraper

Python scraper for the jobs of **SOCIETATEA DE PRODUCERE A ENERGIEI ELECTRICE IN HIDROCENTRALE ”HIDROELECTRICA” SA BUCURESTI SUCURSALA HIDROCENTRALE CLUJ** (CIF 13346961) for peviitor.ro.

Source: https://www.hidroelectrica.ro/announcement (public announcements of all Hidroelectrica branches).

## How it works

1. Downloads the announcements page (all announcements are on a single page).
2. Keeps only the announcements of the Cluj branch ("SH Cluj" in the title).
3. Keeps only real openings: "Anunț concurs", "Anunț (organizare) probă practică" and internship selection interviews.
   Candidate lists, results, postponements and errata are ignored.
4. Keeps only open ads: applications close **2 working days before the contest date** written at the end of the title
   (weekends and fixed-date public holidays are skipped; Easter/Pentecost are not).
5. Takes the job title from the announcement ("MASINIST TURBINE" -> "Mașinist turbine").
6. Sets the location to the locality of the **work point** (e.g. CHE Gilău II -> Gilău), using the verified table
   `WORKPLACE_LOCALITIES`. An unknown work point is **not uploaded** and the run ends with an error,
   so it can be checked and added to the table.
7. With `--upload`, sends the jobs to the peviitor API.

## Why it runs locally

hidroelectrica.ro does not answer requests coming from GitHub Actions servers: the connection
times out (`[Errno 110] Connection timed out`) even with a 180 s timeout, while from Romania
the page loads in under a second. So the workflow has **no daily schedule**:

- on every push it only runs the tests;
- the scraper is run **locally**, once or twice a week: `python scraper.py --upload`;
- a manual run of the workflow (Actions -> scrape -> Run workflow) can check if the site
  has started answering GitHub again.

## Run

    python scraper.py            # dry run, prints the jobs
    python scraper.py --upload   # sends the jobs to peviitor

## Tests

    python -m unittest discover tests -v
