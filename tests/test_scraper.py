import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import scraper

OPEN_CLUJ = (
    "Anunt concurs, cu recrutare interna si externa, pentru 1 post de MASINIST TURBINE "
    "la CHE GILAU II/Sectia Expl. Somes Colibita, din cadrul SH CLUJ – 09.12.2026"
)
OTHER_BRANCH = (
    "Anunt concurs cu recrutare interna si externa pentru ocupare pe durata nedeterminata "
    "1 post de gestionar depozit la Serviciul Administrativ si Logistica - SH Hateg - 17.12.2026"
)
RESULTS = (
    "Anunt rezultate concurs cu recrutare interna si externa, pentru 1 post de INGINER "
    "la Serviciul Mentenanta, din cadrul SH CLUJ – 12.10.2026"
)
CANDIDATES = (
    "SH CLUJ_Lista candidati concurs recrutare interna si externa pentru un post de "
    "Inginer la Serviciul Mentenanta din cadrul SH Cluj_01.10.2026"
)
UNDERSCORE = (
    "Anunt concurs recrutare interna si externa_durata nedeterminata_1 post de electrician "
    "sef tura la Sectia Exploatare Cris Aval_UHE Oradea_SH Cluj_04.08.2026"
)
INTERNSHIP = (
    "Anunț interviu selecție pentru 2 programe internship, mașinist turbine la "
    "CHE Lugașu/Secția Exploatare Criș-Aval/UHE Oradea/SH Cluj (2 programe) – 14.08.2026"
)
INTERNSHIP_UPPER = (
    "Anunt interviu INTERNSHIP program inginer (funcție asimilată) la Biroul Monitorizare "
    "si Diagnoza (1 program), din cadrul SH Cluj – 07.09.2026"
)
TWO_POSTS = (
    "Anunt concurs, cu recrutare interna si externa, pentru 1 post de ELECTRICIAN SEF TURA "
    "la Serviciul Mentenanta si 1 post de INGINER la Biroul Monitorizare, din cadrul SH CLUJ – 09.12.2026"
)

LIST_HTML = f"""
<a href="/announcement/aaa-1">{OPEN_CLUJ}</a>
<a href="/announcement/aaa-1">{OPEN_CLUJ}</a>
<a href="/announcement/bbb-2"><span>Anun&#539; &amp; test</span></a>
<a href="/contact">Contact</a>
"""


class TestFindAnnouncements(unittest.TestCase):
    def test_reads_links_once_with_full_url(self):
        ads = scraper.find_announcements(LIST_HTML)
        self.assertEqual(
            [ad["url"] for ad in ads],
            [
                "https://www.hidroelectrica.ro/announcement/aaa-1",
                "https://www.hidroelectrica.ro/announcement/bbb-2",
            ],
        )

    def test_cleans_tags_and_entities(self):
        ads = scraper.find_announcements(LIST_HTML)
        self.assertEqual(ads[1]["title"], "Anunț & test")


class TestFilters(unittest.TestCase):
    def test_job_ads(self):
        self.assertTrue(scraper.is_job_ad(OPEN_CLUJ))
        self.assertTrue(scraper.is_job_ad(UNDERSCORE))
        self.assertTrue(scraper.is_job_ad(INTERNSHIP))
        self.assertTrue(scraper.is_job_ad(INTERNSHIP_UPPER))

    def test_results_and_candidate_lists_are_not_jobs(self):
        self.assertFalse(scraper.is_job_ad(RESULTS))
        self.assertFalse(scraper.is_job_ad(CANDIDATES))

    def test_only_cluj_branch(self):
        self.assertTrue(scraper.is_cluj(OPEN_CLUJ))
        self.assertTrue(scraper.is_cluj(UNDERSCORE))
        self.assertFalse(scraper.is_cluj(OTHER_BRANCH))


class TestDates(unittest.TestCase):
    def test_contest_date_is_last_date_in_title(self):
        self.assertEqual(scraper.contest_date(OPEN_CLUJ), date(2026, 12, 9))
        self.assertIsNone(scraper.contest_date("Anunt concurs fara data"))

    def test_deadline_two_working_days_before(self):
        # Wednesday 09.12.2026 -> Monday 07.12.2026
        self.assertEqual(scraper.registration_deadline(date(2026, 12, 9)), date(2026, 12, 7))

    def test_deadline_skips_weekend(self):
        # Tuesday 15.12.2026 -> Friday 11.12.2026
        self.assertEqual(scraper.registration_deadline(date(2026, 12, 15)), date(2026, 12, 11))

    def test_deadline_skips_public_holidays(self):
        # Thursday 03.12.2026 -> 02.12 (Wed), skip 01.12 and 30.11 -> Friday 27.11.2026
        self.assertEqual(scraper.registration_deadline(date(2026, 12, 3)), date(2026, 11, 27))

    def test_is_open(self):
        self.assertTrue(scraper.is_open(OPEN_CLUJ, date(2026, 12, 7)))
        self.assertFalse(scraper.is_open(OPEN_CLUJ, date(2026, 12, 8)))


class TestParsing(unittest.TestCase):
    def test_title_with_diacritics(self):
        self.assertEqual(scraper.parse_positions(OPEN_CLUJ), [("Mașinist turbine", "CHE GILAU II")])

    def test_underscore_title(self):
        self.assertEqual(
            scraper.parse_positions(UNDERSCORE),
            [("Electrician șef tură", "Sectia Exploatare Cris Aval")],
        )

    def test_internship_titles(self):
        self.assertEqual(
            scraper.parse_positions(INTERNSHIP), [("Internship mașinist turbine", "CHE Lugașu")]
        )
        self.assertEqual(
            scraper.parse_positions(INTERNSHIP_UPPER),
            [("Internship inginer", "Biroul Monitorizare si Diagnoza")],
        )

    def test_locality(self):
        self.assertEqual(scraper.find_locality("CHE GILAU II"), "Gilău")
        self.assertEqual(scraper.find_locality("Serviciul Mentenanta"), "Cluj-Napoca")
        self.assertIsNone(scraper.find_locality("CHE Necunoscuta"))


class TestBuildJob(unittest.TestCase):
    def test_job_fields(self):
        job, unknown = scraper.build_job({"url": "https://x/1", "title": OPEN_CLUJ})
        self.assertEqual(unknown, [])
        self.assertEqual(job["title"], "Mașinist turbine")
        self.assertEqual(job["location"], ["Gilău"])
        self.assertEqual(job["cif"], "13346961")
        self.assertEqual(job["workmode"], "on-site")
        self.assertEqual(job["status"], "scraped")
        self.assertNotIn("Romania", job["location"])

    def test_two_posts_in_one_ad(self):
        job, unknown = scraper.build_job({"url": "https://x/2", "title": TWO_POSTS})
        self.assertEqual(unknown, [])
        self.assertEqual(job["title"], "Electrician șef tură, Inginer")
        self.assertEqual(job["location"], ["Cluj-Napoca"])

    def test_unknown_work_point_blocks_job(self):
        job, unknown = scraper.build_job({"url": "https://x/3", "title": UNDERSCORE})
        self.assertIsNone(job)
        self.assertEqual(unknown, ["Sectia Exploatare Cris Aval"])

    def test_no_position_blocks_job(self):
        job, unknown = scraper.build_job({"url": "https://x/4", "title": "Anunt concurs SH Cluj"})
        self.assertIsNone(job)


if __name__ == "__main__":
    unittest.main()
