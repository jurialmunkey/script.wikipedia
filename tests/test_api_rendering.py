import functools
import importlib.util
import pathlib
import sys
import types
import unittest


class _WindowXMLDialog:
    def __init__(self):
        self.properties = {}

    def clearProperty(self, key):
        self.properties.pop(key, None)

    def setProperty(self, key, value):
        self.properties[key] = value


class _KodiPlugin:
    def __init__(self, *args, **kwargs):
        pass

    def get_localized(self, value):
        return str(value)

    def get_setting(self, *args, **kwargs):
        return ''


class _RequestAPI:
    def __init__(self, *args, **kwargs):
        pass


class _BusyDialog:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _load_api():
    xbmc = types.ModuleType('xbmc')
    xbmc.getUserAgent = lambda: 'test'
    xbmc.getInfoLabel = lambda *args: ''
    xbmc.Monitor = type('Monitor', (), {})
    xbmcgui = types.ModuleType('xbmcgui')
    xbmcgui.WindowXMLDialog = _WindowXMLDialog
    xbmcgui.DialogProgressBG = type('DialogProgressBG', (), {})
    xbmcgui.Dialog = type('Dialog', (), {})
    xbmcgui.ListItem = type('ListItem', (), {})

    jurialmunkey = types.ModuleType('jurialmunkey')
    reqapi = types.ModuleType('jurialmunkey.reqapi')
    reqapi.RequestAPI = _RequestAPI
    dialog = types.ModuleType('jurialmunkey.dialog')
    dialog.BusyDialog = _BusyDialog
    plugin = types.ModuleType('jurialmunkey.plugin')
    plugin.KodiPlugin = _KodiPlugin
    ftools = types.ModuleType('jurialmunkey.ftools')
    ftools.cached_property = functools.cached_property

    modules = {
        'xbmc': xbmc,
        'xbmcgui': xbmcgui,
        'jurialmunkey': jurialmunkey,
        'jurialmunkey.reqapi': reqapi,
        'jurialmunkey.dialog': dialog,
        'jurialmunkey.plugin': plugin,
        'jurialmunkey.ftools': ftools,
    }
    sys.modules.update(modules)

    path = pathlib.Path(__file__).parents[1] / 'resources' / 'lib' / 'api.py'
    spec = importlib.util.spec_from_file_location('wikipedia_api_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


API = _load_api()


class WikipediaRenderingTests(unittest.TestCase):
    def setUp(self):
        self.wiki = API.WikipediaAPI.__new__(API.WikipediaAPI)
        self.wiki._wiki_tag_link = '[LINK]{}[/LINK]'
        self.wiki._wiki_tag_bold = '[B]{}[/B]'
        self.wiki._wiki_tag_emph = '[I]{}[/I]'
        self.wiki._wiki_tag_sups = '{}'

    def _response(self, html):
        return {'parse': {'text': {'*': html}}}

    def test_accepts_current_and_string_response_shapes(self):
        self.assertEqual(
            self.wiki._raw_html({'parse': {'text': {'*': '<p>A</p>'}}}),
            '<p>A</p>')
        self.assertEqual(
            self.wiki._raw_html({'parse': {'text': '<p>B</p>'}}),
            '<p>B</p>')
        self.assertEqual(self.wiki._raw_html(None), '')

    def test_removes_infobox_navigation_and_reference_chrome(self):
        data = self._response(
            '<table class="infobox"><tr><td>Sidebar</td></tr></table>'
            '<div class="hatnote">Disambiguation</div>'
            '<p>Article prose.</p>'
            '<div class="mw-heading mw-heading2"><h2>Gameplay</h2></div>'
            '<p>Section prose.</p>'
            '<div class="mw-references-wrap">References</div>')
        text = self.wiki.parse_text(data)
        self.assertNotIn('Sidebar', text)
        self.assertNotIn('Disambiguation', text)
        self.assertNotIn('References', text)
        self.assertIn('Article prose.', text)
        self.assertIn('[B]Gameplay[/B]', text)
        self.assertIn('Section prose.', text)

    def test_links_exclude_removed_chrome_but_keep_article_links(self):
        data = self._response(
            '<table class="infobox"><a href="/wiki/Sidebar" '
            'title="Sidebar">Sidebar</a></table>'
            '<p><a href="/wiki/Kept" title="Kept">Kept</a></p>'
            '<p><a href="/wiki/Help:Contents" '
            'title="Help:Contents">Help</a></p>')
        self.assertEqual(self.wiki.parse_links(data), ['Kept'])

    def test_missing_backdrop_results_are_safe(self):
        api = API.WikimediaAPI.__new__(API.WikimediaAPI)
        api.get_titles = lambda query: None
        self.assertIsNone(api.get_backdrop('missing'))

    def test_image_selection_skips_invalid_dimensions(self):
        meta = API.WikipediaGUIMeta.__new__(API.WikipediaGUIMeta)
        meta.title = 'Test'
        meta.wikipedia = types.SimpleNamespace(
            get_section=lambda *args: {},
            parse_image=lambda data: [
                {'src': '//bad', 'width': 'auto', 'height': '100'},
                {'src': '//small', 'width': '16', 'height': '16'},
                {'src': '//valid', 'width': '100', 'height': '100'}])
        self.assertEqual(meta.get_image(0)['src'], '//valid')

    def test_image_urls_and_stale_properties(self):
        gui = API.WikipediaGUI.__new__(API.WikipediaGUI)
        _WindowXMLDialog.__init__(gui)
        gui.gui_meta = types.SimpleNamespace(
            get_image=lambda x: {'src': '//image', 'alt': 'Poster'},
            overview_img=None)
        gui.set_image(1)
        self.assertEqual(gui.properties['Image'], 'https://image')
        self.assertEqual(gui.properties['ImageText'], 'Poster')

        gui.gui_meta = types.SimpleNamespace(
            get_image=lambda x: {
                'src': 'https://upload.wikimedia.org/image.jpg',
                'title': 'Absolute'},
            overview_img=None)
        gui.set_image(1)
        self.assertEqual(
            gui.properties['Image'],
            'https://upload.wikimedia.org/image.jpg')

        gui.gui_meta = types.SimpleNamespace(
            get_image=lambda x: None,
            overview_img=None)
        gui.set_image(1)
        self.assertNotIn('Image', gui.properties)
        self.assertNotIn('ImageText', gui.properties)

    def test_section_link_navigation_preserves_history(self):
        gui = API.WikipediaGUI.__new__(API.WikipediaGUI)
        gui.gui_meta = types.SimpleNamespace(
            title='Current article',
            get_links=lambda x: ['Linked article'])
        gui._gui_list = types.SimpleNamespace(getSelectedPosition=lambda: 2)
        gui.getFocusId = lambda: API.WIKI_LIST_ID
        opened = []
        initialized = []
        gui.do_setup = lambda title: opened.append(title)
        gui.do_init = lambda: initialized.append(True)
        original_dialog = API.xbmcgui.Dialog
        API.xbmcgui.Dialog = lambda: types.SimpleNamespace(
            select=lambda heading, items: 0)
        try:
            gui.do_click()
        finally:
            API.xbmcgui.Dialog = original_dialog
        self.assertEqual(gui.history, ['Current article'])
        self.assertEqual(opened, ['Linked article'])
        self.assertEqual(initialized, [True])


if __name__ == '__main__':
    unittest.main()
