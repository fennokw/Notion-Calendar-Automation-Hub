import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
import json
import zipfile
from export_canvas_course import Canvas, CourseExport, ExportError, select_course, safe_name, archive_course

class ExportTests(unittest.TestCase):
    def test_selector(self):
        courses = [{'id': 7, 'name': 'Unified Engineering', 'course_code': '16.001'},
                   {'id': 8, 'name': 'Unified Systems', 'course_code': '16.002'}]
        self.assertEqual(select_course(courses, '7')['id'], 7)
        self.assertEqual(select_course(courses, '16.002')['id'], 8)
        self.assertRaises(ExportError, select_course, courses, 'Unified')
        self.assertRaises(ExportError, select_course, courses, '999')

    def test_path_safety(self):
        self.assertNotIn('/', safe_name('../../escape'))
        self.assertNotIn('\\', safe_name('a\\b'))

    def test_pagination(self):
        api = Canvas('https://canvas.example.edu', 'fake')
        # requests Response supports context management; use MagicMock.
        from unittest.mock import MagicMock
        a, b = MagicMock(), MagicMock()
        for obj in (a,b):
            obj.__enter__.return_value = obj
        a.json.return_value = [{'id': 1}]
        a.links = {'next': {'url': 'https://canvas.example.edu/api/v1/courses?page=2'}}
        a.url = 'https://canvas.example.edu/api/v1/courses'
        b.json.return_value = [{'id': 2}]
        b.links = {}
        api.request = Mock(side_effect=[a,b])
        self.assertEqual(list(api.many('/api/v1/courses')), [{'id': 1}, {'id': 2}])
        self.assertIsNone(api.request.call_args_list[1].args[1])

    def test_cross_origin_api_rejected(self):
        session = Mock()
        api = Canvas('https://canvas.example.edu', 'fake', session)
        with self.assertRaises(ExportError):
            api.request('https://other.example/api/v1/courses')
        session.get.assert_not_called()

    def test_download_redirect_no_token(self):
        session = Mock()
        a, b = Mock(), Mock()
        a.status_code, a.is_redirect, a.headers = 302, True, {'Location': 'https://cdn.example/file'}
        b.status_code, b.is_redirect = 200, False
        session.get.side_effect = [a,b]
        api = Canvas('https://canvas.example.edu', 'fake', session)
        api.request('/files/1/download', download=True)
        self.assertEqual(session.get.call_args_list[0].kwargs['headers']['Authorization'], 'Bearer fake')
        self.assertEqual(session.get.call_args_list[1].kwargs['headers'], {})

    def test_archive_and_partial_report(self):
        api = Mock()
        api.base = 'https://canvas.example.edu'
        course = {'id': 7, 'name': 'Course', 'course_code': '16.001'}
        def one(path, params=None):
            if '/pages/' in path:
                return {'page_id': 5, 'title': 'Notes', 'body': '<p>Study this</p>'}
            return {'syllabus_body': '<p>Course syllabus</p>'}
        def many(path, params=None):
            if path.endswith('/modules'):
                return iter([{'id': 1, 'name': 'Week 1'}])
            if path.endswith('/modules/1/items'):
                return iter([{'id': 3, 'type': 'Page', 'page_url': 'notes', 'title': 'Notes'}])
            if path.endswith('/assignments'):
                return iter([{'id': 9, 'name': 'Problem set', 'description': '<p>Find x</p>'}])
            if path.endswith('/files'):
                return iter([{'id': 10, 'display_name': 'notes.pdf'}, {'id': 11, 'display_name': 'missing.pdf'}])
            return iter([])
        def download(file, dest):
            if file['id'] == 11:
                raise ExportError('HTTP 403')
            dest.write_bytes(b'%PDF-example')
            return 12, 'hash'
        api.one.side_effect = one
        api.many.side_effect = many
        api.download.side_effect = download
        with tempfile.TemporaryDirectory() as tmp:
            path, manifest = archive_course(api, course, Path(tmp))
            self.assertEqual(len(manifest['resources']), 4)
            self.assertEqual(len(manifest['issues']), 1)
            with zipfile.ZipFile(path) as z:
                self.assertIn('COURSE_INDEX.md', z.namelist())
                self.assertIn('files/10-notes.pdf', z.namelist())
                self.assertEqual(json.loads(z.read('MANIFEST.json'))['course']['id'], 7)

if __name__ == '__main__':
    unittest.main()
