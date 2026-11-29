"""Locale coverage, routing and metadata regressions for the generated static pages."""
from html.parser import HTMLParser
import json
import re
import unittest
from urllib.parse import urlsplit

from test_site import ROOT, build
from localization import LANGUAGES, LOCALES, catalog, page_url


class Copy(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.strings, self.tags = set(), []
        self.feed(html)

    def add(self, value):
        value = ' '.join(value.split())
        if value:
            self.strings.add(value)

    def handle_data(self, data):
        self.add(data)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        for name in ('alt', 'aria-label', 'aria-roledescription', 'title'):
            if name in attrs:
                self.add(attrs[name])
        if tag == 'meta' and (attrs.get('name') == 'description' or attrs.get('property') in ('og:title', 'og:description')):
            self.add(attrs['content'])


class LocalizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.company = json.loads((ROOT / 'config/company.json').read_text(encoding='utf-8'))
        cls.pages = build.render_pages(cls.company)

    def test_all_visitor_copy_has_reviewed_translations(self):
        translations = catalog()
        identities = {
            'Deries Garment', 'PT Deries Garment Nusantara', 'Indonesia',
            'PT Deries Garment Nusantara · Indonesia',
            'PT Deries Garment Nusantara · Tasikmalaya, Indonesia',
            'English', 'Melayu', 'konveksi', 'pengepul', 'WhatsApp Business',
            'Instagram', 'BootstrapMade', '©', 'deriesgarment.com',
            'https://deriesgarment.com/', self.company['official_email'],
        }
        for path, html in self.pages.items():
            if path.startswith(('id/', 'ms/')):
                continue
            for value in Copy(html).strings:
                if value in identities or re.fullmatch(r'\d+|\d{2} \w+ \d{4}', value):
                    continue
                for lang in ('id', 'ms'):
                    self.assertIn(value, translations[lang], f'{path}: untranslated {value!r}')

    def test_equivalent_pages_language_links_and_metadata(self):
        self.assertEqual(len(self.pages), 12)
        for path in ('index.html', 'verify/index.html', 'verify/document/index.html', '404.html'):
            for lang in LANGUAGES:
                key = (lang + '/' if lang != 'en' else '') + path
                tags = Copy(self.pages[key]).tags
                switches = [a for tag, a in tags if tag == 'a' and 'data-language' in a]
                self.assertEqual(len(switches), 3, key)
                self.assertEqual([a['data-language'] for a in switches if 'aria-current' in a], [lang])
                for a in switches:
                    self.assertEqual(a['href'], page_url(path, a['data-language']))
                canonical = next(a['href'] for tag, a in tags if tag == 'link' and a.get('rel') == 'canonical')
                self.assertEqual(canonical, 'https://deriesgarment.com' + page_url(path, lang))
                alternates = [a for tag, a in tags if tag == 'link' and a.get('rel') == 'alternate']
                self.assertEqual(len(alternates), 4)
                locale = next(a['content'] for tag, a in tags if tag == 'meta' and a.get('property') == 'og:locale')
                self.assertEqual(locale, LOCALES[lang])
                for tag, a in tags:
                    if tag != 'a' or 'data-language' in a:
                        continue
                    href = urlsplit(a.get('href', ''))
                    if lang != 'en' and href.path and not href.scheme and not href.netloc:
                        self.assertTrue(href.path.startswith('/' + lang + '/'), (key, href.path))

    def test_locale_specific_terms_and_verification_boundary(self):
        self.assertIn('Koleksi Mukena Anda', self.pages['id/index.html'])
        self.assertIn('Koleksi Telekung Anda', self.pages['ms/index.html'])
        self.assertIn('Halaman ini belum memverifikasi dokumen apa pun.', self.pages['id/verify/document/index.html'])
        self.assertIn('Tiada dokumen yang telah disahkan melalui halaman ini.', self.pages['ms/verify/document/index.html'])
        self.assertIn('subject=Permintaan%20konfirmasi%20dokumen', self.pages['id/verify/document/index.html'])
        self.assertIn('subject=Permohonan%20pengesahan%20dokumen', self.pages['ms/verify/document/index.html'])

    def test_month_names_are_localized(self):
        company = dict(self.company, information_updated_at='2026-08-24')
        pages = build.render_pages(company)
        self.assertIn('24 Agustus 2026', pages['id/verify/index.html'])
        self.assertIn('24 Ogos 2026', pages['ms/verify/index.html'])


if __name__ == '__main__':
    unittest.main()
