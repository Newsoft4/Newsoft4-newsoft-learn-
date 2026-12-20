"""The ten free collections every institution starts with."""

from django.db import migrations

START = [
    ("OpenStax", "Rice University", "collection",
     "Sciences, mathematics, business, social sciences, humanities",
     "Free textbooks for first and second year courses, written and reviewed by lecturers. Each book can be read online or downloaded.",
     "Web pages, PDF", "Open licence (Creative Commons)",
     "https://openstax.org/subjects"),
    ("Open Textbook Library", "University of Minnesota", "collection", "All subjects",
     "A catalogue of open textbooks from many universities, with reviews written by lecturers who have used them.",
     "Varies by book: web pages, PDF, EPUB", "Open licences",
     "https://open.umn.edu/opentextbooks"),
    ("Directory of Open Access Books", "DOAB Foundation", "collection",
     "All academic subjects",
     "A search index of peer-reviewed academic books that their publishers have made free to read.",
     "Mostly PDF, some EPUB", "Open access",
     "https://www.doabooks.org/"),
    ("OAPEN Library", "OAPEN Foundation", "collection",
     "Humanities and social sciences",
     "Free academic books from university presses and other scholarly publishers.",
     "PDF, some EPUB", "Open access",
     "https://library.oapen.org/"),
    ("Project Gutenberg", "Project Gutenberg", "collection",
     "Literature, history, philosophy, classic works",
     "Tens of thousands of older books whose copyright has ended. No registration is needed.",
     "Web pages, EPUB, plain text", "Public domain in the United States",
     "https://www.gutenberg.org/"),
    ("LibriVox", "LibriVox volunteers", "audio", "Literature and classic works",
     "Audiobooks of public-domain books, read aloud by volunteers. Listen online or download.",
     "MP3 audio", "Public domain",
     "https://librivox.org/"),
    ("African Journals Online", "AJOL", "journals",
     "Research published in Africa, including Nigeria",
     "Research journals published in African countries. Many articles are free to download; some ask for payment.",
     "PDF", "Open access for many journals",
     "https://www.ajol.info/"),
    ("NOUN e-Courseware", "National Open University of Nigeria", "courses",
     "Nigerian university courses by faculty, level and semester",
     "Course materials written for the National Open University of Nigeria. Choose a faculty, then search for the course.",
     "PDF", "Free for educational use, not for commercial use",
     "https://nou.edu.ng/ecourseware/"),
    ("Wikibooks", "Wikimedia volunteers", "collection", "All subjects",
     "Free textbooks written and improved by volunteers. Quality varies, so ask your lecturer before relying on one.",
     "Web pages", "Open licence (Creative Commons Attribution-ShareAlike)",
     "https://en.wikibooks.org/"),
    ("MIT OpenCourseWare", "Massachusetts Institute of Technology", "courses",
     "Engineering, sciences, economics, management, humanities",
     "Lecture notes, reading lists, assignments and recorded lectures from university courses.",
     "Web pages, PDF, video", "Open licence for non-commercial use (Creative Commons)",
     "https://ocw.mit.edu/"),
]


def add(apps, schema_editor):
    Resource = apps.get_model("classroom", "Resource")
    for title, author, kind, subject, about, formats, licence, link in START:
        Resource.objects.get_or_create(
            title=title,
            institution=None,
            defaults=dict(
                author=author, kind=kind, subject=subject, about=about,
                formats=formats, licence=licence, link=link,
            ),
        )


class Migration(migrations.Migration):
    dependencies = [("classroom", "0006_free_books")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
