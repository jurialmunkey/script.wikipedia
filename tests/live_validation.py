"""Low-traffic opt-in validation against live MediaWiki APIs.

This script deliberately makes three requests per article: section metadata,
the overview, and one content section.
"""

import json
import urllib.parse
import urllib.request

from test_api_rendering import API


USER_AGENT = (
    'Wikipedia for Kodi PR validation '
    '(https://github.com/aryan-j/script.wikipedia)')


def request(language, **params):
    params.update({'action': 'parse', 'format': 'json', 'redirects': ''})
    url = (
        f'https://{language}.wikipedia.org/w/api.php?'
        f'{urllib.parse.urlencode(params)}')
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.load(response)


def validate(language, title, require_links=False):
    wiki = API.WikipediaAPI.__new__(API.WikipediaAPI)
    wiki._wiki_tag_link = '[LINK]{}[/LINK]'
    wiki._wiki_tag_bold = '[B]{}[/B]'
    wiki._wiki_tag_emph = '[I]{}[/I]'
    wiki._wiki_tag_sups = '{}'

    metadata = request(language, page=title, prop='sections')
    sections = metadata['parse']['sections']
    if not sections:
        raise AssertionError(f'{title}: no sections')

    overview = request(
        language, page=title, prop='text', section='0',
        disabletoc='1', disablelimitreport='1', disableeditsection='1',
        mobileformat='1')
    section = request(
        language, page=title, prop='text', section=sections[0]['index'],
        disabletoc='1', disablelimitreport='1', disableeditsection='1',
        mobileformat='1')

    overview_text = wiki.parse_text(overview)
    section_text = wiki.parse_text(section)
    section_links = wiki.parse_links(section)
    if len(overview_text) < 100:
        raise AssertionError(f'{title}: overview too short')
    if len(section_text) < 100:
        raise AssertionError(f'{title}: section too short')
    if require_links and not section_links:
        raise AssertionError(f'{title}: section links missing')

    return {
        'language': language,
        'title': title,
        'sections': len(sections),
        'overview_length': len(overview_text),
        'section_length': len(section_text),
        'section_links': len(section_links),
    }


if __name__ == '__main__':
    cases = (
        ('en', 'Dune (2021 film)', True),
        ('fr', 'Elden Ring', False),
    )
    print(json.dumps([validate(*case) for case in cases], indent=2))
