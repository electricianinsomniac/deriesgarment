"""Build reviewed Indonesian and Malaysian Malay copy into standalone HTML pages."""
from datetime import date
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import quote, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = {'en': 'English', 'id': 'Indonesia', 'ms': 'Melayu'}
LOCALES = {'en': 'en_US', 'id': 'id_ID', 'ms': 'ms_MY'}


def catalog():
    rows = json.loads((ROOT / 'config/translations.json').read_text(encoding='utf-8'))
    if len({row[0] for row in rows}) != len(rows):
        raise ValueError('Duplicate translation source')
    if any(len(row) != 3 or not all(isinstance(x, str) and x for x in row) for row in rows):
        raise ValueError('Every translation needs English, Indonesian and Malaysian Malay copy')
    return {lang: {row[0]: row[index] for row in rows} for index, lang in enumerate(LANGUAGES)}


def page_url(path, lang):
    return '/' + (lang + '/' if lang != 'en' else '') + path.removesuffix('index.html')


class LocalizedHTML(HTMLParser):
    def __init__(self, source, lang, translations, paths, company):
        super().__init__(convert_charrefs=True)
        self.lang, self.translations, self.paths = lang, translations, paths
        self.output = []
        self.verbatim = 0
        self.updated = date.fromisoformat(company['information_updated_at'])
        self.date_text = self.updated.strftime('%d %B %Y')
        self.feed(source)

    def translate(self, value):
        key = ' '.join(value.split())
        translated = self.translations.get(key)
        if key == self.date_text and self.lang != 'en':
            months = {
                'id': 'Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember',
                'ms': 'Januari Februari Mac April Mei Jun Julai Ogos September Oktober November Disember',
            }
            day, _, year = key.split()
            translated = f'{day} {months[self.lang].split()[self.updated.month - 1]} {year}'
        if translated is None:
            return value
        return re.sub(r'\S(?:[\s\S]*\S)?', lambda _: translated, value, count=1)

    def url(self, value, tag, attrs):
        url = urlsplit(value)
        if url.scheme == 'mailto' and url.query.startswith('subject='):
            subjects = {
                'Document%20verification%20request': {'id': 'Permintaan konfirmasi dokumen', 'ms': 'Permohonan pengesahan dokumen'},
                'Suspicious%20communication%20report': {'id': 'Laporan pesan mencurigakan', 'ms': 'Laporan mesej mencurigakan'},
            }
            subject = subjects.get(url.query.removeprefix('subject='), {}).get(self.lang)
            if subject:
                return urlunsplit(url._replace(query='subject=' + quote(subject)))
        if url.scheme or url.netloc or not url.path:
            return value
        path = url.path.lstrip('/')
        candidate = path + 'index.html' if not path or path.endswith('/') else path
        if tag == 'a' and candidate in self.paths:
            return urlunsplit(url._replace(path=page_url(candidate, self.lang)))
        # Homepage assets were relative; locale pages are nested directories.
        return urlunsplit(url._replace(path='/' + path))

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        updated = []
        for name, value in attrs:
            if value is not None:
                if tag == 'html' and name == 'lang':
                    value = self.lang
                elif name in ('alt', 'aria-label', 'aria-roledescription', 'title'):
                    value = self.translate(value)
                elif tag == 'meta' and name == 'content':
                    if values.get('property') == 'og:locale':
                        value = LOCALES[self.lang]
                    elif values.get('name') == 'description' or values.get('property') in ('og:title', 'og:description'):
                        value = self.translate(value)
                elif name in ('href', 'src') and 'data-language' not in values and values.get('rel') not in ('canonical', 'alternate'):
                    value = self.url(value, tag, values)
            updated.append(name if value is None else f'{name}="{escape(value, quote=True)}"')
        self.output.append('<' + tag + (' ' + ' '.join(updated) if updated else '') + '>')
        if tag in ('script', 'style'):
            self.verbatim += 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.output[-1] = self.output[-1][:-1] + ' />'

    def handle_endtag(self, tag):
        self.output.append(f'</{tag}>')
        if tag in ('script', 'style'):
            self.verbatim -= 1

    def handle_data(self, data):
        self.output.append(data if self.verbatim else escape(self.translate(data), quote=False))

    def handle_comment(self, data):
        self.output.append('<!--' + data + '-->')

    def handle_decl(self, decl):
        self.output.append('<!' + decl + '>')


def localize_pages(pages, company):
    dictionaries = catalog()
    result = {}
    for path, source in pages.items():
        # Replace generated language metadata on subsequent homepage builds.
        source = re.sub(r'\s*<!-- BEGIN LANGUAGES -->.*?<!-- END LANGUAGES -->', '', source, flags=re.S)
        for lang in LANGUAGES:
            switches = '<div class="dg-language-switch" role="group" aria-label="Choose language">' + ''.join(
                f'<a href="{page_url(path, code)}" data-language="{code}" lang="{code}" hreflang="{code}"'
                + (' aria-current="true"' if code == lang else '') + f'>{name}</a>'
                for code, name in LANGUAGES.items()) + '</div>'
            html = source.replace('<!-- LANGUAGE SWITCH -->', '<!-- LANGUAGE SWITCH -->' + switches)
            canonical = 'https://deriesgarment.com' + page_url(path, lang)
            html = re.sub(r'(<link rel="canonical" href=")[^"]+', lambda m: m[1] + canonical, html)
            html = re.sub(r'(<meta property="og:url" content=")[^"]+', lambda m: m[1] + canonical, html)
            alternates = '\n  <!-- BEGIN LANGUAGES -->\n' + '\n'.join(
                f'  <link rel="alternate" hreflang="{code}" href="https://deriesgarment.com{page_url(path, code)}">'
                for code in LANGUAGES) + f'\n  <link rel="alternate" hreflang="x-default" href="https://deriesgarment.com{page_url(path, "en")}">\n  <!-- END LANGUAGES -->\n'
            html = html.replace('</head>', alternates + '</head>')
            if lang != 'en':
                html = ''.join(LocalizedHTML(html, lang, dictionaries[lang], pages, company).output)
            result[(lang + '/' if lang != 'en' else '') + path] = html
    return result
